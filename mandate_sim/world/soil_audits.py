"""Terraced farmland soil fertility audits and pollution blight monitoring.

Implements Sections 020, 023, and 099 of the Mandate of Eternity specification:
- Logs `soil_audit_logs` recording integer fertility index (`0..100`) and
  condition (`fertile`, `depleted`, `blighted`).
- Responds directly to `ecological_pollution_sites` critical load and
  `climate_audit_logs` extreme volatility.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE soil_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    steward INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    fertility_pct INTEGER NOT NULL CHECK(fertility_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('fertile','depleted','blighted'))
);
CREATE INDEX so_al_by_site_yr ON soil_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SoilAuditEntry:
    """Compact summary of a farmland soil fertility audit."""
    fertility_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_soil_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_poll = _has_table(db, 'ecological_pollution_sites')
    has_clim = _has_table(db, 'climate_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'soil-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        stw = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('farmer')) ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not stw:
            continue
        pid = stw[0]
        polluted = bool(
            has_poll
            and db.execute(
                "SELECT 1 FROM ecological_pollution_sites WHERE settlement=? AND status='critical' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        extreme = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_audit_logs WHERE settlement=? AND year=? AND volatility='extreme' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        penalty = (26 if polluted else 0) + (18 if extreme else 0)
        fert = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if fert >= 66:
            status = 'fertile'
        elif fert >= 40:
            status = 'depleted'
        else:
            status = 'blighted'
        db.execute(
            '''INSERT INTO soil_audit_logs(settlement,steward,year,fertility_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, fert, status),
        )


def step(world, year):
    if not rules.get(world.db, 'soil-audits-enabled'):
        return
    _step_soil_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display farmland soil fertility audits and blight alerts."""
    for sid, site_id, pid, yr, fert, status in page_rows(
        db,
        '''SELECT id,settlement,steward,year,fertility_pct,status
           FROM soil_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SoilAudit #{sid} | site #{site_id} steward #{pid} yr {yr} | '
            f'fertility={fert}% ({status})'
        )
