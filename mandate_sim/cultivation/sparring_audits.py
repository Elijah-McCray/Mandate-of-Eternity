"""Sect sparring match safety audits tracking injuries and suspension triggers.

Implements Sections 018, 051, and 068 of the Mandate of Eternity specification:
- Logs `sparring_audit_logs` recording integer safety index (`0..100`) and
  bout status (`safe`, `injury_spike`, `suspended`).
- Responds directly to `meridian_audit_logs` blocked channels and
  `clinic_supply_logs` depleted reserves.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE sparring_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    referee INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    safety_pct INTEGER NOT NULL CHECK(safety_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('safe','injury_spike','suspended'))
);
CREATE INDEX sp_al_by_site_yr ON sparring_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SparringAuditEntry:
    """Compact summary of a sect sparring safety audit."""
    safety_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_sparring_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_mer = _has_table(db, 'meridian_audit_logs')
    has_cli = _has_table(db, 'clinic_supply_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'sparring-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        ref = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND (people.realm>0 OR EXISTS(SELECT 1 FROM path_practitioners p WHERE p.person=people.id)) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not ref:
            continue
        pid = ref[0]
        blocked = bool(
            has_mer
            and db.execute(
                "SELECT 1 FROM meridian_audit_logs WHERE settlement=? AND status='blocked' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        depleted = bool(
            has_cli
            and db.execute(
                "SELECT 1 FROM clinic_supply_logs WHERE settlement=? AND status='depleted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (20 if blocked else 0) + (22 if depleted else 0)
        safe = max(5, min(100, 92 - rng.randrange(24) - penalty))
        if safe >= 68:
            status = 'safe'
        elif safe >= 42:
            status = 'injury_spike'
        else:
            status = 'suspended'
        db.execute(
            '''INSERT INTO sparring_audit_logs(settlement,referee,year,safety_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, safe, status),
        )


def step(world, year):
    if not rules.get(world.db, 'sparring-audits-enabled'):
        return
    _step_sparring_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display sect sparring match safety audits."""
    for sid, site_id, pid, yr, safe, status in page_rows(
        db,
        '''SELECT id,settlement,referee,year,safety_pct,status
           FROM sparring_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SparAudit #{sid} | site #{site_id} ref #{pid} yr {yr} | '
            f'safety={safe}% ({status})'
        )
