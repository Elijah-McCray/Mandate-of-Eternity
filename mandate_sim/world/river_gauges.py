"""Hydrological river gauge stations, crest levels, and flood/drought alerts.

Implements Sections 008, 020, and 052 of the Mandate of Eternity specification:
- Logs `river_gauge_readings` tracking integer crest height, silt load index,
  and alert status (`normal`, `flood_watch`, `low_water`).
- Responds directly to `climate_year_states` regimes and `canal_dredging_logs`
  silting conditions.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE river_gauge_readings(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    observer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    crest_cm INTEGER NOT NULL CHECK(crest_cm>=0),
    silt_index INTEGER NOT NULL CHECK(silt_index BETWEEN 0 AND 100),
    alert_status TEXT NOT NULL CHECK(alert_status IN ('normal','flood_watch','low_water'))
);
CREATE INDEX rgr_by_site_yr ON river_gauge_readings(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class GaugeReading:
    """Compact summary of an annual hydrological river gauge reading."""
    crest_cm: int
    silt_index: int
    alert_status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_gauges(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_canal = _has_table(db, 'canal_dredging_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'river-gauge', site_id, year)
        if rng.randrange(100) >= 26:
            continue
        obs = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not obs:
            continue
        pid = obs[0]
        regime = 'normal'
        if has_clim:
            row = db.execute(
                'SELECT regime FROM climate_year_states WHERE settlement=? AND year=?',
                (site_id, year),
            ).fetchone()
            if row:
                regime = row[0]
        silted = bool(
            has_canal
            and db.execute(
                "SELECT 1 FROM canal_dredging_logs WHERE settlement=? AND status='silted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        silt = min(100, 18 + rng.randrange(36) + (28 if silted else 0))
        if regime == 'monsoon':
            crest = 310 + rng.randrange(160)
            alert = 'flood_watch'
        elif regime == 'drought':
            crest = 60 + rng.randrange(70)
            alert = 'low_water'
        else:
            crest = 150 + rng.randrange(120)
            alert = 'flood_watch' if silted and crest > 250 else 'normal'
        db.execute(
            '''INSERT INTO river_gauge_readings(settlement,observer,year,crest_cm,silt_index,alert_status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, crest, silt, alert),
        )


def step(world, year):
    if not rules.get(world.db, 'river-gauges-enabled'):
        return
    _step_gauges(world.db, year, world.seed)


def inspect(db, page=1):
    """Display hydrological river gauge readings and alert status."""
    for gid, site_id, pid, yr, crest, silt, alert in page_rows(
        db,
        '''SELECT id,settlement,observer,year,crest_cm,silt_index,alert_status
           FROM river_gauge_readings ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Gauge #{gid} | site #{site_id} obs #{pid} yr {yr} | '
            f'crest={crest}cm silt={silt} ({alert})'
        )
