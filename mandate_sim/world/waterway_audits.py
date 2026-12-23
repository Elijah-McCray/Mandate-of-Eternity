"""Navigable waterway, lock, and crossing infrastructure audits.

Implements Sections 026, 052, and 106 of the Mandate of Eternity specification:
- Logs `waterway_audit_logs` recording integer navigability percentage (`0..100`)
  and channel standing (`navigable`, `shallow`, `blocked`).
- Responds directly to `canal_dredging_logs` silted readings and
  `bridge_audit_logs` restricted or closed crossings.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE waterway_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    overseer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    navigability_pct INTEGER NOT NULL CHECK(navigability_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('navigable','shallow','blocked'))
);
CREATE INDEX ww_al_by_site_yr ON waterway_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class WaterwayAuditEntry:
    """Compact summary of a navigable waterway audit."""
    navigability_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_waterway_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_canal = _has_table(db, 'canal_dredging_logs')
    has_br = _has_table(db, 'bridge_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'ww-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        ov = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not ov:
            continue
        pid = ov[0]
        silted = bool(
            has_canal
            and db.execute(
                "SELECT 1 FROM canal_dredging_logs WHERE settlement=? AND status='silted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        br_bad = bool(
            has_br
            and db.execute(
                "SELECT 1 FROM bridge_audit_logs WHERE settlement=? AND status<>'sound' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if silted else 0) + (20 if br_bad else 0)
        nav = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if nav >= 68:
            status = 'navigable'
        elif nav >= 42:
            status = 'shallow'
        else:
            status = 'blocked'
        db.execute(
            '''INSERT INTO waterway_audit_logs
               (settlement,overseer,year,navigability_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, nav, status),
        )


def step(world, year):
    if not rules.get(world.db, 'waterway-audits-enabled'):
        return
    _step_waterway_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, nav, status in page_rows(
        db,
        '''SELECT id,settlement,overseer,year,navigability_pct,status
           FROM waterway_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'WaterwayAudit #{aid} site #{site} overseer #{pid} yr {yr} '
            f'[{status}] | navigability {nav}%'
        )
