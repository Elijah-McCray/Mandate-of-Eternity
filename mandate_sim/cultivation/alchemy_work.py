"""Timed alchemy batches with herb custody, equipment use, and paid brewers."""

from mandate_sim.economy import material_holds
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE alchemy_brew_work(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    sect INTEGER NOT NULL REFERENCES organizations(id), formula TEXT NOT NULL,
    quality INTEGER NOT NULL CHECK(quality BETWEEN 0 AND 100),
    expected_yield INTEGER NOT NULL CHECK(expected_yield>=0),
    lifetime INTEGER NOT NULL CHECK(lifetime>0), funds INTEGER NOT NULL CHECK(funds>0),
    paid INTEGER NOT NULL DEFAULT 0 CHECK(paid BETWEEN 0 AND funds),
    batch INTEGER UNIQUE REFERENCES alchemy_batches(id),
    closed_tick INTEGER, result TEXT, CHECK((closed_tick IS NULL)=(result IS NULL))
);
CREATE UNIQUE INDEX pending_sect_alchemy ON alchemy_brew_work(sect) WHERE closed_tick IS NULL;
CREATE INDEX alchemy_work_history ON alchemy_brew_work(batch,work);
"""


def commission(db, year, sect, site, brewer, formula, quality):
    """Commission.

    Parameters: db, year, sect, site, brewer, formula, quality.
    """
    from mandate_sim.world import fields

    if db.execute('SELECT 1 FROM alchemy_brew_work WHERE sect=? AND closed_tick IS NULL',
                  (sect,)).fetchone():
        return False
    db.execute('SAVEPOINT commission_alchemy')
    try:
        work = tasks.start(db, actor=brewer, site=site, activity='brew alchemy batch',
                           slot='public workshop', now=scheduler.year_tick(year), duration=120,
                           context={'sect': sect, 'formula': formula.name}, motive='prepare cultivation medicine')
        if not work:
            raise tasks.Unavailable('Brewer unavailable')
        fields.bind(db, work, site, minimum=30, maximum_taint=70)
        for herb, quantity in formula.ingredients:
            if not material_holds.reserve(db, work, herb, quantity, source_kind='herb storage'):
                raise tasks.Unavailable(f'{herb} unavailable')
        if not material_holds.reserve_municipal(db, work, 'tools', 2):
            raise tasks.Unavailable('Alchemy equipment unavailable')
        funds = 6
        if not db.execute('UPDATE settlement_economy SET treasury=treasury-? '
                          'WHERE settlement=? AND treasury>=?', (funds, site, funds)).rowcount:
            raise tasks.Unavailable('Brewer wages unavailable')
        expected = min(8, 2 + quality // 18) if quality >= 28 else 0
        db.execute('''INSERT INTO alchemy_brew_work
            (work,sect,formula,quality,expected_yield,lifetime,funds)
            VALUES(?,?,?,?,?,?,?)''', (work, sect, formula.name, quality, expected, formula.lifespan, funds))
        return True
    except tasks.Unavailable:
        db.execute('ROLLBACK TO commission_alchemy')
        return False
    finally:
        db.execute('RELEASE commission_alchemy')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    from mandate_sim.world import fields

    row = db.execute('''SELECT
        w.sect,
        w.formula,
        w.quality,
        w.expected_yield,
        w.lifetime
    FROM alchemy_brew_work w JOIN organizations o ON o.id=w.sect
        WHERE w.work=? AND w.closed_tick IS NULL AND o.dissolved IS NULL AND o.home=?''',
                     (order.id, order.site)).fetchone()
    if row is None or not fields.suitable(db, order.id):
        return tasks.Outcome('Sponsoring sect unavailable', 'interrupted', 0)
    sect, formula, quality, yield_count, lifetime = row
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
    ).fetchone():
        principles = db.execute(
            'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
            (order.site,),
        ).fetchone()[0]
        if principles:
            quality = min(100, quality + min(8, principles * 2))
    from mandate_sim.economy import trade_standards
    std_bonus = trade_standards.domain_bonus(db, order.site, 'dosage')
    if std_bonus:
        quality = min(100, quality + std_bonus)
    year = order.due // scheduler.DAYS_PER_YEAR
    batch = db.execute('''INSERT INTO alchemy_batches(sect,settlement,brewer,formula,made,
        expires,quality,produced,remaining) VALUES(?,?,?,?,?,?,?,?,?)''',
                       (sect, order.site, order.actor, formula, year, year + lifetime, quality, yield_count, yield_count)).lastrowid
    inputs = db.execute('''SELECT
        material,
        quantity,
        settlement
    FROM work_material_holds
        WHERE work=? ORDER BY material''', (order.id,)).fetchall()
    db.executemany('''INSERT INTO alchemy_batch_inputs
        (batch,line,material,units,source_settlement,certainty) VALUES(?,?,?,?,?,'recorded')''',
                   ((batch, line, material, units, site) for line, (material, units, site) in enumerate(inputs, 1)))
    db.execute('UPDATE alchemy_brew_work SET batch=? WHERE work=?', (batch, order.id))
    latest = db.execute('SELECT max(year) FROM field_cycles WHERE site=?',
                        (order.site,)).fetchone()[0]
    field_year = max(year, latest + 1) if latest is not None else year
    fields.flux(db, order.site, field_year, 'brewing', batch,
                pressure=2 + yield_count // 2, taint=1 if yield_count else 4)
    record(db, year, 'tonic_brewed' if yield_count else 'alchemy_failed', order.actor,
           f'Work #{order.id} produced {yield_count} doses of {formula} in batch #{batch} for sect #{sect}; '
           f'field effects assigned to year {field_year}')
    return tasks.Outcome(f'Alchemy batch #{batch} yielded {yield_count} doses')


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    row = db.execute('SELECT funds FROM alchemy_brew_work WHERE work=? AND closed_tick IS NULL',
                     (order.id,)).fetchone()
    if row is None:
        return
    paid = row[0] if status == 'completed' else 0
    material_holds.settle(db, order.id, tick, consume=status == 'completed')
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
               (row[0] - paid, order.site))
    if paid:
        db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person)
            DO UPDATE SET amount=personal_savings.amount+excluded.amount''', (order.actor, paid))
    db.execute('UPDATE alchemy_brew_work SET paid=?,closed_tick=?,result=? WHERE work=?',
               (paid, tick, status, order.id))


def inspect(db, sect, page=1):
    """Inspect.

    Parameters: db, sect, page.
    """
    for work, brewer, formula, quality, expected, batch, paid, state, start, due in page_rows(db, """
        SELECT a.work,w.actor,a.formula,a.quality,a.expected_yield,a.batch,a.paid,
               w.status,w.started,w.due
        FROM alchemy_brew_work a JOIN work_orders w ON w.id=a.work
        WHERE a.sect=? ORDER BY a.work DESC
    """, (sect,), page):
        print(f'Work #{work} | brewer #{brewer} | {formula} quality {quality} | {state}')
        print(
            f'  Expected {expected} doses | batch {batch or "-"} | paid {paid} | ticks {start}-{due}')
        for material, quantity, consumed, closed, source in db.execute('''SELECT
            material,
            quantity,
            consumed,
            settled_tick,
            source_kind
        FROM work_material_holds WHERE work=?
            UNION ALL SELECT material,quantity,consumed,settled_tick,'municipal stock'
                FROM work_municipal_holds WHERE work=? ORDER BY material''', (work, work)):
            custody = 'held' if closed is None else f'used {consumed}, returned {quantity-consumed}'
            print(f'  {material} x{quantity} from {source} | {custody}')
