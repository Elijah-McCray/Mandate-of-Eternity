"""Slow source damage and annual field flux over the existing well stock."""

from mandate_sim.runtime import scheduler
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get

SCHEMA = """
CREATE TABLE field_sources(
    site INTEGER PRIMARY KEY REFERENCES settlements(id),
    condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    pollution INTEGER NOT NULL CHECK(pollution BETWEEN 0 AND 100),
    overload INTEGER NOT NULL CHECK(overload>=0),
    quiet INTEGER NOT NULL CHECK(quiet>=0),
    regime TEXT NOT NULL,
    version INTEGER NOT NULL,
    reviewed INTEGER NOT NULL
);
CREATE TABLE field_flux(
    site INTEGER NOT NULL REFERENCES field_sources(site),
    year INTEGER NOT NULL,
    issue TEXT NOT NULL,
    origin INTEGER NOT NULL,
    pressure INTEGER NOT NULL CHECK(pressure>=0),
    taint INTEGER NOT NULL CHECK(taint>=0),
    restoration INTEGER NOT NULL CHECK(restoration>=0),
    PRIMARY KEY(site,year,issue,origin)
);
CREATE TABLE field_cycles(
    site INTEGER NOT NULL REFERENCES field_sources(site),
    year INTEGER NOT NULL,
    pressure INTEGER NOT NULL,
    tolerance INTEGER NOT NULL,
    exposure INTEGER NOT NULL,
    condition INTEGER NOT NULL,
    pollution INTEGER NOT NULL,
    regime TEXT NOT NULL,
    PRIMARY KEY(site,year)
);
CREATE TABLE field_dependencies(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    site INTEGER NOT NULL REFERENCES field_sources(site),
    version INTEGER NOT NULL,
    minimum INTEGER NOT NULL,
    maximum_taint INTEGER NOT NULL
);
CREATE INDEX field_dependents ON field_dependencies(site,version);
CREATE TABLE field_notices(
    site INTEGER NOT NULL REFERENCES field_sources(site),
    version INTEGER NOT NULL,
    event INTEGER NOT NULL REFERENCES scheduled_events(id),
    affected INTEGER,
    PRIMARY KEY(site,version)
);
"""


def register(db, year):
    """Register.

    Parameters: db, year.
    """
    db.execute("""
        INSERT OR IGNORE INTO field_sources
        SELECT id,100,0,0,0,'clear',1,? FROM settlements
    """, (year,))


def flux(db, site, year, issue, origin, pressure=0, taint=0, restoration=0):
    """Flux.

    Parameters: db, site, year, issue, origin, pressure, taint, restoration.
    """
    db.execute("""
        INSERT OR IGNORE INTO field_flux VALUES(?,?,?,?,?,?,?)
    """, (site, year, issue, origin, pressure, taint, restoration))


def bind(db, work, site, minimum, maximum_taint):
    """Bind.

    Parameters: db, work, site, minimum, maximum_taint.
    """
    db.execute("""
        INSERT INTO field_dependencies SELECT ?,site,version,?,?
        FROM field_sources WHERE site=?
    """, (work, minimum, maximum_taint, site))


def suitable(db, work):
    """Suitable.

    Parameters: db, work.
    """
    return not db.execute("""
        SELECT 1 FROM field_dependencies d JOIN field_sources f ON f.site=d.site
        WHERE d.work=? AND (f.condition<d.minimum OR f.pollution>d.maximum_taint)
    """, (work,)).fetchone()


def notify(db, event):
    """Notify.

    Parameters: db, event.
    """
    from mandate_sim.runtime import tasks
    site = event.subject_id
    version = event.payload['version']
    row = db.execute("""
        SELECT affected FROM field_notices WHERE site=? AND version=? AND event=?
    """, (site, version, event.id)).fetchone()
    if not row or row[0] is not None:
        return
    affected = 0
    for work, in db.execute("""
        SELECT d.work FROM field_dependencies d JOIN work_orders w ON w.id=d.work
        WHERE d.site=? AND d.version<? AND w.status='active' ORDER BY d.work
    """, (site, version)).fetchall():
        if not suitable(db, work):
            order = tasks.lookup(db, work)
            tasks.interrupt(db, order, event.due_tick, 'field no longer supports production')
            affected += 1
        else:
            db.execute('UPDATE field_dependencies SET version=? WHERE work=?', (version, work))
    db.execute('UPDATE field_notices SET affected=? WHERE event=?', (affected, event.id))


def collect(db, year):
    """Collect.

    Parameters: db, year.
    """
    register(db, year)
    for site, amount, stress in db.execute("""SELECT
        settlement,
        granted,
        stress
    FROM spirit_well_years WHERE year=? ORDER BY settlement
    """, (year,)):
        flux(db, site, year, 'well', site, amount, max(0, stress - 60) // 10)
    for attempt, site, scattered in db.execute("""SELECT
        attempt,
        site,
        scattered
    FROM terrain_imprints WHERE formed=? ORDER BY attempt
    """, (year,)):
        flux(db, site, year, 'trial', attempt, scattered, scattered // 3)
    for batch, site, produced, quality in db.execute("""SELECT
        id,
        settlement,
        produced,
        quality
    FROM alchemy_batches WHERE made=?
          AND NOT EXISTS(SELECT 1 FROM field_flux f WHERE f.site=alchemy_batches.settlement
              AND f.issue='brewing' AND f.origin=alchemy_batches.id)
        ORDER BY id
    """, (year,)):
        flux(db, site, year, 'brewing', batch, 2 + produced // 2, 1 if produced else 4)
    for formation, site, strength in db.execute("""SELECT
        id,
        settlement,
        strength
    FROM formations WHERE retired IS NULL ORDER BY id
    """):
        flux(db, site, year, 'formation', formation, max(1, strength // 3))


def regime(condition, taint, exposure):
    """Regime.

    Parameters: condition, taint, exposure.
    """
    if condition < 30:
        return 'degraded'
    if taint >= 55:
        return 'polluted'
    if exposure >= 16:
        return 'overdrawn'
    if condition < 80:
        return 'recovering'
    return 'clear'


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    collect(db, year)
    rate = get(db, 'field-recovery')
    rows = db.execute("""
        SELECT f.site,f.condition,f.pollution,f.overload,f.quiet,f.regime,f.version,s.qi,
            coalesce(sum(x.pressure),0),coalesce(sum(x.taint),0),coalesce(sum(x.restoration),0)
        FROM field_sources f JOIN settlements s ON s.id=f.site
        LEFT JOIN field_flux x ON x.site=f.site AND x.year=?
        WHERE f.reviewed<=? AND NOT EXISTS(
            SELECT 1 FROM field_cycles c WHERE c.site=f.site AND c.year=?)
        GROUP BY f.site ORDER BY f.site
    """, (year, year, year)).fetchall()
    for site, health, taint, exposure, quiet, prior, version, qi, load, waste, relief in rows:
        tolerance = max(2, (6 + qi // 5) * health // 100)
        excess = max(0, load - tolerance)
        exposure = max(0, exposure + excess - (0 if excess else 4 + relief))
        taint = min(100, max(0, taint + waste - rate - relief))
        quiet = quiet + 1 if not excess and taint < 35 else 0
        damage = min(6, exposure // 20 + max(0, taint - 65) // 15)
        recovered = min(3, relief // 3 + int(quiet >= 4 and year % 2 == 0 and rate > 0))
        health = min(100, max(0, health + recovered - damage))
        state = regime(health, taint, exposure)
        version += int(state != prior)
        db.execute("""
            UPDATE field_sources SET condition=?,pollution=?,overload=?,quiet=?,regime=?,
                version=?,reviewed=? WHERE site=?
        """, (health, taint, exposure, quiet, state, version, year, site))
        db.execute('INSERT INTO field_cycles VALUES(?,?,?,?,?,?,?,?)',
                   (site, year, load, tolerance, exposure, health, taint, state))
        if state != prior:
            tick = scheduler.year_tick(year)
            event = scheduler.schedule(db, due_tick=tick + 1, created_tick=tick, phase=5,
                                       subject_type='settlement', subject_id=site, kind='field_change',
                                       payload={'version': version}, dedupe_key=f'field:{site}:{version}')
            db.execute('INSERT INTO field_notices VALUES(?,?,?,NULL)', (site, version, event))
            record(db, year, 'field_change', None, f'Settlement #{site}: {prior} to {state}')
        if taint >= 60:
            db.execute("""
                UPDATE spirit_habitats SET disturbance=min(100,disturbance+?)
                WHERE settlement=?
            """, (1 + (taint - 60) // 15, site))


def renewal(db, site, base):
    """Renewal.

    Parameters: db, site, base.
    """
    row = db.execute('SELECT condition,pollution FROM field_sources WHERE site=?',
                     (site,)).fetchone()
    if not row:
        return base
    condition, taint = row
    return max(0, base * max(0, condition - taint // 2) // 100)


def inspect(db, site, page):
    """Inspect.

    Parameters: db, site, page.
    """
    for year, pressure, tolerance, exposure, condition, taint, state in page_rows(db, """
        SELECT year,pressure,tolerance,exposure,condition,pollution,regime
        FROM field_cycles WHERE site=? ORDER BY year DESC
    """, (site,), page):
        print(f'{year} {state} | pressure {pressure}/{tolerance} | exposure {exposure} '
              f'| source {condition} | pollution {taint}')
        for issue, load, waste, relief in db.execute("""
            SELECT issue,sum(pressure),sum(taint),sum(restoration) FROM field_flux
            WHERE site=? AND year=? GROUP BY issue ORDER BY issue
        """, (site, year)):
            print(f'  {issue} | demand {load}, waste {waste}, recovery {relief}')
