"""Timed artifact commissions with shared stock escrow and paid artisans."""

from mandate_sim.economy import material_holds
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.population.expertise import proficiency
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE artifact_commission_work(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    sect INTEGER NOT NULL REFERENCES organizations(id),
    beneficiary INTEGER NOT NULL REFERENCES people(id),
    repair INTEGER REFERENCES artifacts(id), artifact INTEGER REFERENCES artifacts(id),
    model TEXT NOT NULL, affinity INTEGER NOT NULL, quality INTEGER NOT NULL CHECK(quality>0),
    funds INTEGER NOT NULL CHECK(funds>0), paid INTEGER NOT NULL DEFAULT 0 CHECK(paid BETWEEN 0 AND funds),
    restored INTEGER NOT NULL DEFAULT 0 CHECK(restored>=0),
    closed_tick INTEGER, result TEXT, CHECK((closed_tick IS NULL)=(result IS NULL))
);
CREATE UNIQUE INDEX pending_artifact_patron ON artifact_commission_work(sect) WHERE closed_tick IS NULL;
CREATE UNIQUE INDEX pending_artifact_repair ON artifact_commission_work(repair) WHERE closed_tick IS NULL;
CREATE INDEX artifact_commission_history ON artifact_commission_work(artifact,work);
"""


def commission(db, year, seed, sect, site, leader, affinity, qi, smith, repair):
    """Commission.

    Parameters: db, year, seed, sect, site, leader, affinity, qi, smith, repair.
    """
    from mandate_sim.cultivation.artifacts import MODELS
    from mandate_sim.world import fields

    if db.execute('SELECT 1 FROM artifact_commission_work WHERE sect=? AND closed_tick IS NULL',
                  (sect,)).fetchone():
        return False
    if repair:
        target = db.execute(
            'SELECT name,quality,affinity FROM artifacts WHERE id=?', (repair[0],)).fetchone()
        if target is None:
            return False
        model, quality, affinity = target
        beneficiary = repair[1]
    else:
        rng = rng_for(seed, 'forge', year, sect)
        model = rng.choice(MODELS)
        quality = 4 + qi // 12 + smith[1] // 15 + \
            rng.randrange(4) + proficiency(db, smith[0], 'artisan') // 22
        beneficiary = leader
    db.execute('SAVEPOINT commission_artifact')
    try:
        work = tasks.start(db, actor=smith[0], site=site, activity='refine artifact', slot='public workshop',
                           now=scheduler.year_tick(year), duration=60 if repair else 180,
                           context={'sect': sect, 'artifact': repair[0] if repair else 0},
                           motive='repair a worn implement' if repair else 'forge a sect implement')
        if not work:
            raise tasks.Unavailable('Artisan unavailable')
        fields.bind(db, work, site, minimum=25, maximum_taint=75)
        for material, amount in (('ore', 3 if repair else 12), ('tools', 4 if repair else 8)):
            if not material_holds.reserve_municipal(db, work, material, amount):
                raise tasks.Unavailable('Artifact material unavailable')
        if not repair and material_holds.reserve(db, work, 'fittings', 2):
            quality += 3
        funds = 4 if repair else 10
        if not db.execute('UPDATE settlement_economy SET treasury=treasury-? '
                          'WHERE settlement=? AND treasury>=?', (funds, site, funds)).rowcount:
            raise tasks.Unavailable('Artifact wages unavailable')
        db.execute('''INSERT INTO artifact_commission_work
            (work,sect,beneficiary,repair,model,affinity,quality,funds) VALUES(?,?,?,?,?,?,?,?)''',
                   (work, sect, beneficiary, repair[0] if repair else None, model, affinity, quality, funds))
        return True
    except tasks.Unavailable:
        db.execute('ROLLBACK TO commission_artifact')
        return False
    finally:
        db.execute('RELEASE commission_artifact')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    from mandate_sim.cultivation import artifacts
    from mandate_sim.cultivation.fauna import infuse
    from mandate_sim.world import fields

    row = db.execute('''SELECT
        c.sect,
        c.beneficiary,
        c.repair,
        c.model,
        c.affinity,
        c.quality
    FROM artifact_commission_work c JOIN organizations o ON o.id=c.sect
        JOIN people p ON p.id=c.beneficiary
        WHERE c.work=? AND c.closed_tick IS NULL AND o.dissolved IS NULL AND o.home=?
          AND p.death IS NULL AND p.home=?''', (order.id, order.site, order.site)).fetchone()
    if row is None or not fields.suitable(db, order.id):
        return tasks.Outcome('Artifact sponsor or recipient unavailable', 'interrupted', 0)
    sect, beneficiary, repair, model, affinity, quality = row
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
    std_bonus = trade_standards.domain_bonus(db, order.site, 'alloy_grade')
    if std_bonus:
        quality = min(100, quality + std_bonus)
    year = order.due // scheduler.DAYS_PER_YEAR
    restored = 0
    if repair is not None:
        item = db.execute('''SELECT durability FROM artifacts WHERE id=? AND patron=?
            AND owner=? AND lost IS NULL''', (repair, sect, beneficiary)).fetchone()
        if item is None or item[0] >= 100:
            return tasks.Outcome('Repair target changed or already restored', 'interrupted', 0)
        identity = repair
        restored = min(35, 100 - item[0])
        db.execute('UPDATE artifacts SET durability=durability+? WHERE id=?', (restored, identity))
        artifacts.provenance(db, year, identity, 'repaired', order.actor, order.site)
    else:
        if db.execute('SELECT 1 FROM artifacts WHERE patron=? AND lost IS NULL', (sect,)).fetchone():
            return tasks.Outcome('Patron already holds an implement', 'interrupted', 0)
        identity = db.execute('''INSERT INTO artifacts
            (name,maker,patron,owner,created,affinity,quality,durability)
            VALUES(?,?,?,?,?,?,?,100)''',
                              (model, order.actor, sect, beneficiary, year, affinity, quality)).lastrowid
        db.execute("INSERT INTO artifact_growth VALUES(?,0,0,?,'observed')", (identity, year))
        # A commission consumes escrowed craft inputs; persist the resulting
        # fitted components and the exact design revision rather than treating
        # the item name as its whole specification.
        artifacts.install_instance(db, year, identity, model, order.actor, affinity, quality, order.site)
        infuse(db, identity, order.site, year)
        artifacts.provenance(db, year, identity, 'forged', order.actor, order.site)
        artifacts.provenance(db, year, identity, 'granted', beneficiary, order.site)
    db.execute('UPDATE artifact_commission_work SET artifact=?,restored=? WHERE work=?',
               (identity, restored, order.id))
    latest = db.execute('SELECT max(year) FROM field_cycles WHERE site=?',
                        (order.site,)).fetchone()[0]
    field_year = max(year, latest + 1) if latest is not None else year
    fields.flux(db, order.site, field_year, 'artifact refinement', identity,
                pressure=1 if repair is not None else max(2, quality // 20),
                taint=0 if repair is not None else int(quality < 35))
    return tasks.Outcome(f'Artifact #{identity} settled by work #{order.id}')


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    row = db.execute('SELECT funds FROM artifact_commission_work WHERE work=? AND closed_tick IS NULL',
                     (order.id,)).fetchone()
    if row is None:
        return
    paid = row[0] if status == 'completed' else 0
    material_holds.settle(db, order.id, tick, consume=status == 'completed')
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
               (row[0] - paid, order.site))
    if paid:
        db.execute('INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person) '
                   'DO UPDATE SET amount=personal_savings.amount+excluded.amount', (order.actor, paid))
    db.execute('UPDATE artifact_commission_work SET paid=?,closed_tick=?,result=? WHERE work=?',
               (paid, tick, status, order.id))


def inspect(db, sect, page=1):
    """Inspect.

    Parameters: db, sect, page.
    """
    for work, actor, repair, artifact, model, restored, funds, paid, state, start, due in page_rows(db, '''
        SELECT c.work,w.actor,c.repair,c.artifact,c.model,c.restored,c.funds,c.paid,w.status,w.started,w.due
        FROM artifact_commission_work c JOIN work_orders w ON w.id=c.work
        WHERE c.sect=? ORDER BY c.work DESC''', (sect,), page):
        print(f'Work #{work} | artisan #{actor} | {model} | {state} | ticks {start}-{due}')
        print(
            f'  Repair {repair or "-"} | artifact {artifact or "-"} | restored {restored} | wages {paid}/{funds}')
        for material, quantity, consumed, closed in db.execute('''SELECT
            material,
            quantity,
            consumed,
            settled_tick
        FROM work_municipal_holds WHERE work=?
            UNION ALL SELECT material,quantity,consumed,settled_tick FROM work_material_holds WHERE work=?
            ORDER BY material''', (work, work)):
            state = 'held' if closed is None else f'used {consumed}, returned {quantity-consumed}'
            print(f'  {material}: {quantity} | {state}')
