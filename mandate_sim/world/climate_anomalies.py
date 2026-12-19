"""Regional climate anomalies, durations and recovery tracking.

Implements Sections 052, 070 and 079 of the Mandate of Eternity specification:
- Multi-year regional weather anomalies (late frost, monsoon surge, dry ridge, mild winter)
- Intensity, affected settlement, duration, and natural recovery records
- Paginated observer inspection for climate anomaly logs
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE climate_anomalies(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    kind TEXT NOT NULL CHECK(kind IN (
        'late_frost','monsoon_surge','dry_ridge','mild_winter','dense_fog'
    )),
    start_year INTEGER NOT NULL,
    end_year INTEGER NOT NULL,
    severity INTEGER NOT NULL CHECK(severity BETWEEN 10 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','ended'))
);
CREATE INDEX climate_anom_by_site ON climate_anomalies(settlement,start_year DESC,id DESC);
"""

KINDS = ('late_frost', 'monsoon_surge', 'dry_ridge', 'mild_winter', 'dense_fog')


def step_anomalies(db, year, seed):
    """Close expired climate anomalies and occasionally trigger new local ones."""
    db.execute(
        "UPDATE climate_anomalies SET status='ended' WHERE status='active' AND end_year<=?",
        (year,),
    )
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 10').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'clim-anom', site, year)
        if rng.randrange(100) >= 14:
            continue
        if db.execute(
            "SELECT 1 FROM climate_anomalies WHERE settlement=? AND status='active'",
            (site,),
        ).fetchone():
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        sev = 20 + rng.randrange(70)
        dur = 1 + rng.randrange(3)
        db.execute(
            '''INSERT INTO climate_anomalies(settlement,kind,start_year,end_year,severity,status)
               VALUES(?,?,?,?,?,'active')''',
            (site, kind, year, year + dur, sev),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'climate-anomalies-enabled'):
        return
    step_anomalies(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """
     * Inspect.
     *
     * Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,settlement,kind,start_year,end_year,severity,status
                 FROM climate_anomalies WHERE settlement=? ORDER BY start_year DESC,id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,settlement,kind,start_year,end_year,severity,status
                 FROM climate_anomalies ORDER BY start_year DESC,id DESC'''
        args = ()
    for aid, s_id, kind, syr, eyr, sev, status in page_rows(db, sql, args, page):
        print(f'#{aid} site #{s_id} [{status}] {kind} ({syr}-{eyr}) | severity {sev}')
