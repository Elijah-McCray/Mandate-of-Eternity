"""Ruin and heritage site preservation audits tracking weathering and closures.

Implements Sections 024, 057, and 079 of the Mandate of Eternity specification:
- Logs `site_audit_logs` recording preservation index (`0..100`) and access
  status (`stable`, `weathering`, `sealed`).
- Responds directly to `climate_audit_logs` extreme volatility and
  `ruin_expeditions` relic-bearing traffic.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE site_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    warden INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    preservation_pct INTEGER NOT NULL CHECK(preservation_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('stable','weathering','sealed'))
);
CREATE INDEX sa_al_by_site_yr ON site_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SiteAuditEntry:
    """Compact summary of a ruin/heritage site preservation audit."""
    preservation_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_site_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_audit_logs')
    has_exp = _has_table(db, 'ruin_expeditions')
    for (site_id,) in sites:
        rng = rng_for(seed, 'site-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        ward = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not ward:
            continue
        pid = ward[0]
        extreme = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_audit_logs WHERE settlement=? AND year=? AND volatility='extreme' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        traffic = bool(
            has_exp
            and db.execute(
                "SELECT 1 FROM ruin_expeditions WHERE settlement=? AND outcome='artifact_found' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if extreme else 0) + (14 if traffic else 0)
        pres = max(5, min(100, 90 - rng.randrange(26) - penalty))
        if pres >= 68:
            status = 'stable'
        elif pres >= 42:
            status = 'weathering'
        else:
            status = 'sealed'
        db.execute(
            '''INSERT INTO site_audit_logs(settlement,warden,year,preservation_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, pres, status),
        )


def step(world, year):
    if not rules.get(world.db, 'site-audits-enabled'):
        return
    _step_site_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display ruin and heritage site preservation audits."""
    for sid, site_id, pid, yr, pres, status in page_rows(
        db,
        '''SELECT id,settlement,warden,year,preservation_pct,status
           FROM site_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SiteAudit #{sid} | site #{site_id} warden #{pid} yr {yr} | '
            f'pres={pres}% ({status})'
        )
