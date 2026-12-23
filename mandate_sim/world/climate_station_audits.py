"""Climate observation station calibration and forecast accuracy audits.

Implements Sections 052, 070, and 089 of the Mandate of Eternity specification:
- Logs `climate_station_audits` recording integer calibration percentage
  (`0..100`) and station standing (`calibrated`, `drifting`, `offline`).
- Responds directly to `climate_audit_logs` anomaly index spikes and
  `almanac_editions` dated publications.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE climate_station_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    observer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    calibration_pct INTEGER NOT NULL CHECK(calibration_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('calibrated','drifting','offline'))
);
CREATE INDEX cs_al_by_site_yr ON climate_station_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ClimateStationAuditEntry:
    """Compact summary of a climate observation station calibration audit."""
    calibration_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_climate_stations(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_ca = _has_table(db, 'climate_audit_logs')
    has_al = _has_table(db, 'almanac_editions')
    for (site_id,) in sites:
        rng = rng_for(seed, 'cs-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        obs = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not obs:
            continue
        pid = obs[0]
        ca_high = bool(
            has_ca
            and db.execute(
                'SELECT 1 FROM climate_audit_logs WHERE settlement=? AND anomaly_index>=65 AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        al_dated = bool(
            has_al
            and db.execute(
                "SELECT 1 FROM almanac_editions WHERE settlement=? AND status='dated' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if ca_high else 0) + (18 if al_dated else 0)
        cal = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if cal >= 68:
            status = 'calibrated'
        elif cal >= 42:
            status = 'drifting'
        else:
            status = 'offline'
        db.execute(
            '''INSERT INTO climate_station_audits
               (settlement,observer,year,calibration_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, cal, status),
        )


def step(world, year):
    if not rules.get(world.db, 'climate-station-audits-enabled'):
        return
    _step_climate_stations(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, cal, status in page_rows(
        db,
        '''SELECT id,settlement,observer,year,calibration_pct,status
           FROM climate_station_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ClimateStation #{aid} site #{site} observer #{pid} yr {yr} '
            f'[{status}] | calibration {cal}%'
        )
