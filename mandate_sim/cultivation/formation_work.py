"""Reserved, timed maintenance of existing spiritual infrastructure."""

from mandate_sim.economy import material_holds
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import causal_effects


SCHEMA = """
CREATE TABLE formation_repair_work(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), formation INTEGER NOT NULL REFERENCES formations(id),
    funds INTEGER NOT NULL CHECK(funds>0), paid INTEGER NOT NULL DEFAULT 0 CHECK(paid BETWEEN 0 AND funds),
    recovered INTEGER NOT NULL DEFAULT 0 CHECK(recovered>=0),
    closed_tick INTEGER, result TEXT, event INTEGER REFERENCES events(id),
    CHECK((closed_tick IS NULL)=(result IS NULL))
);
CREATE UNIQUE INDEX active_formation_repair ON formation_repair_work(formation) WHERE closed_tick IS NULL;
"""

BUILD_SCHEMA = """
CREATE TABLE formation_build_work(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), settlement INTEGER NOT NULL REFERENCES settlements(id),
    sect INTEGER NOT NULL REFERENCES organizations(id), pattern TEXT NOT NULL,
    strength INTEGER NOT NULL CHECK(strength>0), funds INTEGER NOT NULL CHECK(funds>0),
    paid INTEGER NOT NULL DEFAULT 0 CHECK(paid BETWEEN 0 AND funds),
    formation INTEGER UNIQUE REFERENCES formations(id), closed_tick INTEGER, result TEXT,
    CHECK((closed_tick IS NULL)=(result IS NULL))
);
CREATE UNIQUE INDEX pending_formation_site ON formation_build_work(settlement) WHERE closed_tick IS NULL;
"""


def build(db, year, sect, site, actor, pattern, strength, population):
    """Build.

    Parameters: db, year, sect, site, actor, pattern, strength, population.
    """
    if db.execute('SELECT 1 FROM formation_build_work WHERE settlement=? AND closed_tick IS NULL',
                  (site,)).fetchone():
        return False
    db.execute('SAVEPOINT commission_formation')
    try:
        work = tasks.start(db, actor=actor, site=site, activity='construct formation', slot='public workshop',
                           now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR // 2,
                           context={'sect': sect, 'pattern': pattern.name}, motive='build spiritual infrastructure')
        if not work:
            raise tasks.Unavailable('Architect occupied')
        for material, quantity in (('ore', pattern.ore), ('tools', pattern.tools)):
            if not material_holds.reserve_municipal(db, work, material, quantity):
                raise tasks.Unavailable('Construction materials unavailable')
        funds = pattern.coins + population // 90
        if not db.execute('UPDATE settlement_economy SET treasury=treasury-? '
                          'WHERE settlement=? AND treasury>=?', (funds, site, funds)).rowcount:
            raise tasks.Unavailable('Construction funds unavailable')
        db.execute('''INSERT INTO formation_build_work(work,settlement,sect,pattern,strength,funds)
            VALUES(?,?,?,?,?,?)''', (work, site, sect, pattern.name, strength, funds))
        return True
    except tasks.Unavailable:
        db.execute('ROLLBACK TO commission_formation')
        return False
    finally:
        db.execute('RELEASE commission_formation')


def resolve_build(db, order):
    """Resolve build.

    Parameters: db, order.
    """
    from mandate_sim.world import geomancy

    row = db.execute('''SELECT
        b.sect,
        b.pattern,
        b.strength
    FROM formation_build_work b
        JOIN organizations o ON o.id=b.sect WHERE b.work=? AND b.closed_tick IS NULL
          AND o.dissolved IS NULL AND o.home=? AND o.leader IS NOT NULL
          AND NOT EXISTS(SELECT 1 FROM formations f WHERE f.settlement=b.settlement AND f.retired IS NULL)''',
                     (order.id, order.site)).fetchone()
    if row is None:
        return tasks.Outcome('Sponsoring sect or construction site unavailable', 'interrupted', 0)
    sect, pattern, strength = row
    year = order.due // scheduler.DAYS_PER_YEAR
    identity = db.execute('''INSERT INTO formations(settlement,sect,builder,pattern,constructed,integrity,strength)
        VALUES(?,?,?,?,?,100,?)''', (order.site, sect, order.actor, pattern, year, strength)).lastrowid
    fit, _confidence = geomancy.site_formation(db, identity, order.site, year, pattern)
    bonus = max(0, fit - 55) // 8 if fit is not None else 0
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
    ).fetchone():
        principles = db.execute(
            'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
            (order.site,),
        ).fetchone()[0]
        if principles:
            bonus += min(6, principles)
    if bonus:
        db.execute('UPDATE formations SET strength=strength+? WHERE id=?', (bonus, identity))
    db.execute('UPDATE formation_build_work SET formation=? WHERE work=?', (identity, order.id))
    causal_effects.emit(db, 'formation', identity, year, 'formation_built', order.actor,
                        f'Work #{order.id} completed {pattern} #{identity} in settlement #{order.site}',
                        'construction completed')
    return tasks.Outcome(f'Completed formation #{identity}')


def close_build(db, order, tick, status):
    """Close build.

    Parameters: db, order, tick, status.
    """
    row = db.execute('SELECT funds FROM formation_build_work WHERE work=? AND closed_tick IS NULL',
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
    db.execute('UPDATE formation_build_work SET paid=?,closed_tick=?,result=? WHERE work=?',
               (paid, tick, status, order.id))


def inspect_builds(db, site, page=1):
    """Inspect builds.

    Parameters: db, site, page.
    """
    for work, sect, pattern, actor, formation, paid, state, start, due in page_rows(db, """
        SELECT b.work,b.sect,b.pattern,w.actor,b.formation,b.paid,w.status,w.started,w.due
        FROM formation_build_work b JOIN work_orders w ON w.id=b.work
        WHERE b.settlement=? ORDER BY b.work DESC
    """, (site,), page):
        print(f'Work #{work} | {pattern} | sect #{sect} | architect #{actor} | {state}')
        print(f'  Ticks {start}-{due} | formation {formation or "-"} | paid {paid}')


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    rows = db.execute("""SELECT
        f.id,
        f.settlement,
        f.builder
    FROM formations f
        JOIN organizations o ON o.id=f.sect JOIN settlements s ON s.id=f.settlement
        WHERE f.retired IS NULL AND f.integrity BETWEEN 8 AND 74 AND o.dissolved IS NULL
          AND s.shortage=0 AND NOT EXISTS(SELECT 1 FROM formation_repair_work w
              WHERE w.formation=f.id AND w.closed_tick IS NULL)
        ORDER BY f.integrity,f.id""").fetchall()
    for formation, site, builder in rows:
        workers = db.execute("""SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND f.profession='scribe' AND p.comprehension>=60
            ORDER BY p.id=? DESC,f.qualified DESC,p.comprehension DESC,p.id""", (site, builder)).fetchall()
        for (worker,) in workers:
            if tasks.obstacle(db, worker, site):
                continue
            db.execute('SAVEPOINT reserve_formation_repair')
            try:
                work = tasks.start(db, actor=worker, site=site, activity='maintain formation', slot='public workshop',
                                   now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR // 4,
                                   context={'formation': formation}, motive='restore local spiritual infrastructure')
                if not work:
                    raise tasks.Unavailable('Scribe occupied')
                if not material_holds.reserve_municipal(db, work, 'ore', 4):
                    raise tasks.Unavailable('Ore unavailable')
                if not material_holds.reserve_municipal(db, work, 'tools', 5):
                    raise tasks.Unavailable('Tools unavailable')
                if not db.execute('UPDATE settlement_economy SET treasury=treasury-8 '
                                  'WHERE settlement=? AND treasury>=16', (site,)).rowcount:
                    raise tasks.Unavailable('Maintenance funds unavailable')
                db.execute('INSERT INTO formation_repair_work(work,formation,funds) VALUES(?,?,8)',
                           (work, formation))
            except tasks.Unavailable:
                db.execute('ROLLBACK TO reserve_formation_repair')
                continue
            finally:
                db.execute('RELEASE reserve_formation_repair')
            break


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    row = db.execute("""SELECT
        f.id,
        f.integrity
    FROM formation_repair_work w
        JOIN formations f ON f.id=w.formation JOIN organizations o ON o.id=f.sect
        WHERE w.work=? AND w.closed_tick IS NULL AND f.retired IS NULL
          AND f.settlement=? AND o.dissolved IS NULL""", (order.id, order.site)).fetchone()
    if row is None:
        return tasks.Outcome('Formation or sponsoring sect unavailable', 'interrupted', 0)
    formation, before = row
    recovered = min(32, 100 - before)
    db.execute('UPDATE formations SET integrity=integrity+? WHERE id=?', (recovered, formation))
    year = order.due // scheduler.DAYS_PER_YEAR
    db.execute("""INSERT INTO formation_maintenance VALUES(?,?,4,5,8,?)
        ON CONFLICT(formation,year) DO UPDATE SET ore=ore+4,tools=tools+5,coins=coins+8,
            recovered=formation_maintenance.recovered+excluded.recovered""", (formation, year, recovered))
    event = causal_effects.emit(db, 'formation', formation, year, 'formation_repaired', order.actor,
                                f'Work #{order.id} restored formation #{formation} from {before} to {before+recovered}',
                                'scheduled maintenance')
    db.execute('UPDATE formation_repair_work SET recovered=?,event=? WHERE work=?',
               (recovered, event, order.id))
    return tasks.Outcome(f'Formation integrity {before} to {before+recovered}')


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    row = db.execute('SELECT funds FROM formation_repair_work WHERE work=? AND closed_tick IS NULL',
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
    db.execute('UPDATE formation_repair_work SET paid=?,closed_tick=?,result=? WHERE work=?',
               (paid, tick, status, order.id))


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for work, formation, actor, recovered, paid, status, start, due, closed, event in page_rows(db, """
        SELECT r.work,r.formation,w.actor,r.recovered,r.paid,w.status,w.started,w.due,r.closed_tick,r.event
        FROM formation_repair_work r JOIN work_orders w ON w.id=r.work
        WHERE w.site=? ORDER BY r.work DESC
    """, (site,), page):
        print(f'Work #{work} | formation #{formation} | scribe #{actor} | {status} | ticks {start}-{due}')
        print(f'  Restored {recovered} | paid {paid} | closed {closed if closed is not None else "-"} '
              f'| event {event or "-"}')
