"""Seasonal climate station verification audits and extreme-weather flagging.

Implements Sections 008, 052, and 070 of the Mandate of Eternity specification:
- Logs `climate_audit_logs` recording integer anomaly index (`0..100`) and
  volatility rating (`temperate`, `volatile`, `extreme`).
- Responds directly to `climate_year_states` regimes and
  `river_gauge_readings` flood watches.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE climate_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    observer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    anomaly_index INTEGER NOT NULL CHECK(anomaly_index BETWEEN 0 AND 100),
    volatility TEXT NOT NULL CHECK(volatility IN ('temperate','volatile','extreme'))
);
CREATE INDEX cl_al_by_site_yr ON climate_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ClimateAuditEntry:
    """Compact summary of a seasonal climate station audit."""
    anomaly_index: int
    volatility: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_climate_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_gauge = _has_table(db, 'river_gauge_readings')
    for (site_id,) in sites:
        rng = rng_for(seed, 'climate-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        obs = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not obs:
            continue
        pid = obs[0]
        harsh = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime IN ('monsoon','drought','frost')",
                (site_id, year),
            ).fetchone()
        )
        flood = bool(
            has_gauge
            and db.execute(
                "SELECT 1 FROM river_gauge_readings WHERE settlement=? AND year=? AND alert_status='flood_watch' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        idx = min(100, 12 + rng.randrange(32) + (28 if harsh else 0) + (22 if flood else 0))
        if idx >= 68:
            vol = 'extreme'
        elif idx >= 40:
            vol = 'volatile'
        else:
            vol = 'temperate'
        db.execute(
            '''INSERT INTO climate_audit_logs(settlement,observer,year,anomaly_index,volatility)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, idx, vol),
        )


def step(world, year):
    if not rules.get(world.db, 'climate-audits-enabled'):
        return
    _step_climate_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display seasonal climate station audits and volatility ratings."""
    for cid, site_id, pid, yr, idx, vol in page_rows(
        db,
        '''SELECT id,settlement,observer,year,anomaly_index,volatility
           FROM climate_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ClimateAudit #{cid} | site #{site_id} obs #{pid} yr {yr} | '
            f'anomaly={idx} ({vol})'
        )
