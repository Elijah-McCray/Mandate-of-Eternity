"""Funded field and habitat restoration with material and outcome records."""
from mandate_sim.world import fields
from mandate_sim.economy import material_holds,person_cash
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE restoration_projects(
    id INTEGER PRIMARY KEY, site INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, steward INTEGER NOT NULL REFERENCES people(id),
    coins INTEGER NOT NULL CHECK(coins>0), wood INTEGER NOT NULL CHECK(wood>0),
    tools INTEGER NOT NULL CHECK(tools>0), field_relief INTEGER NOT NULL CHECK(field_relief>=0),
    UNIQUE(site,year)
);
CREATE TABLE habitat_restorations(
    project INTEGER NOT NULL REFERENCES restoration_projects(id), species TEXT NOT NULL,
    before INTEGER NOT NULL CHECK(before BETWEEN 0 AND 100),
    after INTEGER NOT NULL CHECK(after BETWEEN 0 AND before), PRIMARY KEY(project,species)
);
"""

WORK_SCHEMA = """
CREATE TABLE restoration_work(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), site INTEGER NOT NULL REFERENCES settlements(id),
    funds INTEGER NOT NULL CHECK(funds>0), paid INTEGER NOT NULL DEFAULT 0 CHECK(paid BETWEEN 0 AND funds),
    project INTEGER UNIQUE REFERENCES restoration_projects(id), field_year INTEGER,
    closed_tick INTEGER, result TEXT, CHECK((closed_tick IS NULL)=(result IS NULL))
);
CREATE UNIQUE INDEX active_restoration_site ON restoration_work(site) WHERE closed_tick IS NULL;
"""


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    fields.register(db, year)
    sites = db.execute("""SELECT
        f.site,
        f.condition,
        f.pollution,
        e.treasury,
        e.tools
    FROM field_sources f JOIN settlement_economy e ON e.settlement=f.site
        JOIN settlements s ON s.id=f.site WHERE s.shortage=0 AND e.treasury>=24 AND e.tools>=4
          AND (f.condition<85 OR f.pollution>=20 OR EXISTS(
            SELECT 1 FROM spirit_habitats h WHERE h.settlement=f.site AND h.disturbance>=55))
          AND (f.site+?)%4=0
          AND NOT EXISTS(SELECT 1 FROM restoration_work w WHERE w.site=f.site AND w.closed_tick IS NULL)
          AND NOT EXISTS(SELECT 1 FROM restoration_projects p WHERE p.site=f.site AND p.year=?)
          ORDER BY f.site""", (year, year)).fetchall()
    for site, condition, pollution, coins, tools in sites:
        steward = db.execute("""SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND f.profession IN ('farmer','healer','scribe')
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 1""", (site,)).fetchone()
        if not steward:
            continue
        db.execute('SAVEPOINT commission_restoration')
        try:
            work = tasks.start(db, actor=steward[0], site=site, activity='restore habitat', slot='public workshop',
                               now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR // 3,
                               context={'site': site}, motive='restore damaged local habitats and spiritual fields')
            if not work:
                raise tasks.Unavailable('Restoration steward unavailable')
            if not material_holds.reserve(db, work, 'wood', 3):
                raise tasks.Unavailable('Restoration wood unavailable')
            if not material_holds.reserve_municipal(db, work, 'tools', 2):
                raise tasks.Unavailable('Restoration tools unavailable')
            if not db.execute('UPDATE settlement_economy SET treasury=treasury-12 '
                              'WHERE settlement=? AND treasury>=24', (site,)).rowcount:
                raise tasks.Unavailable('Restoration funds unavailable')
            db.execute('INSERT INTO restoration_work(work,site,funds) VALUES(?,?,12)', (work, site))
        except tasks.Unavailable:
            db.execute('ROLLBACK TO commission_restoration')
        finally:
            db.execute('RELEASE commission_restoration')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute('''SELECT
        f.condition,
        f.pollution
    FROM restoration_work w
        JOIN field_sources f ON f.site=w.site WHERE w.work=? AND w.closed_tick IS NULL
          AND NOT EXISTS(SELECT 1 FROM restoration_projects p WHERE p.site=w.site AND p.year=?)''',
                     (order.id, year)).fetchone()
    if row is None:
        return tasks.Outcome('Restoration site unavailable or already serviced', 'interrupted', 0)
    condition, pollution = row
    relief = 3 + min(6, pollution // 10 + (100 - condition) // 15)
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
    ).fetchone():
        principles = db.execute(
            'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
            (order.site,),
        ).fetchone()[0]
        if principles:
            relief += min(4, principles)
    project = db.execute('''INSERT INTO restoration_projects(site,year,steward,coins,wood,tools,field_relief)
        VALUES(?,?,?,12,3,2,?)''', (order.site, year, order.actor, relief)).lastrowid
    # Never deposit recovery in a cycle which has already been settled.
    latest = db.execute('SELECT max(year) FROM field_cycles WHERE site=?',
                        (order.site,)).fetchone()[0]
    field_year = max(year, latest + 1) if latest is not None else year
    fields.flux(db, order.site, field_year, 'restoration project', project, restoration=relief)
    habitats = db.execute('SELECT species,disturbance FROM spirit_habitats WHERE settlement=? ORDER BY species',
                          (order.site,)).fetchall()
    for species, before in habitats:
        after = max(0, before - 2 - relief // 2)
        db.execute('UPDATE spirit_habitats SET disturbance=? WHERE settlement=? AND species=?',
                   (after, order.site, species))
        db.execute('INSERT INTO habitat_restorations VALUES(?,?,?,?)',
                   (project, species, before, after))
    db.execute('UPDATE restoration_work SET project=?,field_year=? WHERE work=?',
               (project, field_year, order.id))
    record(db, year, 'habitat_restored', order.actor,
           f'Work #{order.id} completed restoration #{project}; field recovery assigned to year {field_year}')
    return tasks.Outcome(f'Restored {len(habitats)} habitats; field relief {relief}')


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    row = db.execute('SELECT funds FROM restoration_work WHERE work=? AND closed_tick IS NULL',
                     (order.id,)).fetchone()
    if row is None:
        return
    paid = row[0] if status == 'completed' else 0
    material_holds.settle(db, order.id, tick, consume=status == 'completed')
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
               (row[0] - paid, order.site))
    if paid:
        if not person_cash.credit(db,order.actor,paid,year=tick//scheduler.DAYS_PER_YEAR,source=f'Restoration work #{order.id}'):
            raise ValueError('Completed restoration has no payment recipient')
    db.execute('UPDATE restoration_work SET paid=?,closed_tick=?,result=? WHERE work=?',
               (paid, tick, status, order.id))


def inspect_work(db, site, page=1):
    """Inspect work.

    Parameters: db, site, page.
    """
    for work, actor, project, field_year, state, paid, start, due in page_rows(db, """
        SELECT r.work,w.actor,r.project,r.field_year,w.status,r.paid,w.started,w.due
        FROM restoration_work r JOIN work_orders w ON w.id=r.work WHERE r.site=? ORDER BY r.work DESC
    """, (site,), page):
        print(f'Work #{work} | steward #{actor} | ticks {start}-{due} | {state} | paid {paid}')
        print(
            f'  Project {project or "-"} | field recovery year {field_year if field_year is not None else "-"}')


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        id,
        year,
        steward,
        field_relief
    FROM restoration_projects WHERE site=?
        ORDER BY year DESC LIMIT 16 OFFSET ?""", (site, (page - 1) * 15)).fetchall()
    for identity, year, steward, relief in rows[:15]:
        habitats = db.execute(
            'SELECT count(*) FROM habitat_restorations WHERE project=?', (identity,)).fetchone()[0]
        print(f'{year} | project #{identity} | steward #{steward} | field relief {relief} | habitats {habitats}')
    if len(rows) > 15:
        print(f'More projects on page {page+1}.')
