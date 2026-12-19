"""Talisman inscription with reserved inputs and persistent work provenance."""

from mandate_sim.economy import material_holds
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE talisman_inscription_work(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), sect INTEGER NOT NULL REFERENCES organizations(id),
    inscription TEXT NOT NULL, power INTEGER NOT NULL CHECK(power>0),
    quantity INTEGER NOT NULL CHECK(quantity>0), lifetime INTEGER NOT NULL CHECK(lifetime>0),
    batch INTEGER UNIQUE REFERENCES talisman_batches(id),
    closed_tick INTEGER, result TEXT, CHECK((closed_tick IS NULL)=(result IS NULL))
);
CREATE UNIQUE INDEX active_sect_inscription ON talisman_inscription_work(sect) WHERE closed_tick IS NULL;
"""


def commission(db, year, seed, sect, site, scribe, skill, inscription):
    """Commission.

    Parameters: db, year, seed, sect, site, scribe, skill, inscription.
    """
    if db.execute('SELECT 1 FROM talisman_inscription_work WHERE sect=? AND closed_tick IS NULL',
                  (sect,)).fetchone():
        return False
    db.execute('SAVEPOINT commission_talisman')
    try:
        work = tasks.start(db, actor=scribe, site=site, activity='inscribe talismans', slot='public workshop',
                           now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR // 6,
                           context={'sect': sect, 'inscription': inscription.name}, motive='supply sect expeditions')
        if not work:
            raise tasks.Unavailable('Scribe unavailable')
        if not material_holds.reserve_municipal(db, work, 'ore', inscription.ore):
            raise tasks.Unavailable('Ore unavailable')
        if not material_holds.reserve(db, work, inscription.herb, 4, source_kind='herb storage'):
            raise tasks.Unavailable('Inscription herbs unavailable')
        paper = material_holds.reserve(db, work, 'paper', 1)
        quantity = min(4, 1 + skill // 35) + int(paper)
        power = inscription.strength + skill // 15 + \
            rng_for(seed, 'talisman', sect, year).randint(-3, 3)
        db.execute('''INSERT INTO talisman_inscription_work(work,sect,inscription,power,quantity,lifetime)
            VALUES(?,?,?,?,?,?)''', (work, sect, inscription.name, power, quantity, inscription.years))
        return True
    except tasks.Unavailable:
        db.execute('ROLLBACK TO commission_talisman')
        return False
    finally:
        db.execute('RELEASE commission_talisman')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    row = db.execute('''SELECT
        w.sect,
        w.inscription,
        w.power,
        w.quantity,
        w.lifetime
    FROM talisman_inscription_work w JOIN organizations o ON o.id=w.sect
        WHERE w.work=? AND w.closed_tick IS NULL AND o.dissolved IS NULL AND o.home=?''',
                     (order.id, order.site)).fetchone()
    if row is None:
        return tasks.Outcome('Sponsoring sect unavailable', 'interrupted', 0)
    sect, inscription, power, quantity, lifetime = row
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
    ).fetchone():
        principles = db.execute(
            'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
            (order.site,),
        ).fetchone()[0]
        if principles:
            power = min(100, power + min(8, principles * 2))
    from mandate_sim.economy import trade_standards
    std_bonus = trade_standards.domain_bonus(db, order.site, 'rune_grid')
    if std_bonus:
        power = min(100, power + std_bonus)
    year = order.due // scheduler.DAYS_PER_YEAR
    batch = db.execute('''INSERT INTO talisman_batches(sect,home,scribe,inscription,made,expires,
        power,produced,remaining) VALUES(?,?,?,?,?,?,?,?,?)''',
                       (sect, order.site, order.actor, inscription, year, year + lifetime, power, quantity, quantity)).lastrowid
    inputs = db.execute('''SELECT
        material,
        quantity,
        settlement
    FROM work_material_holds WHERE work=?
        UNION ALL SELECT material,quantity,settlement FROM work_municipal_holds WHERE work=?
        ORDER BY material''', (order.id, order.id)).fetchall()
    db.executemany('''INSERT INTO talisman_batch_inputs
        (batch,line,material,units,source_settlement,certainty) VALUES(?,?,?,?,?,'recorded')''',
                   ((batch, line, material, units, site) for line, (material, units, site) in enumerate(inputs, 1)))
    db.execute('UPDATE talisman_inscription_work SET batch=? WHERE work=?', (batch, order.id))
    record(db, year, 'talismans_written', order.actor,
           f'Work #{order.id} wrote {quantity} {inscription} talismans in batch #{batch}')
    return tasks.Outcome(f'Inscribed talisman batch #{batch}')


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    if not db.execute('SELECT 1 FROM talisman_inscription_work WHERE work=? AND closed_tick IS NULL',
                      (order.id,)).fetchone():
        return
    material_holds.settle(db, order.id, tick, consume=status == 'completed')
    db.execute('UPDATE talisman_inscription_work SET closed_tick=?,result=? WHERE work=?',
               (tick, status, order.id))


def inspect(db, sect, page=1):
    """Inspect.

    Parameters: db, sect, page.
    """
    for work, scribe, inscription, quantity, batch, state, start, due in page_rows(db, """
        SELECT t.work,w.actor,t.inscription,t.quantity,t.batch,w.status,w.started,w.due
        FROM talisman_inscription_work t JOIN work_orders w ON w.id=t.work
        WHERE t.sect=? ORDER BY t.work DESC
    """, (sect,), page):
        print(f'Work #{work} | scribe #{scribe} | {inscription} x{quantity} | {state}')
        print(f'  Ticks {start}-{due} | batch {batch or "-"}')
