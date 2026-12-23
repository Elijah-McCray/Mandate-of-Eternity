"""Annual diplomatic treaty compliance audits and boundary-dispute checks.

Implements Sections 026, 060, and 076 of the Mandate of Eternity specification:
- Logs `treaty_audit_logs` recording compliance score (`0..100`) and verdict
  (`upheld`, `strained`, `violated`).
- Penalizes standing directly when `boundary_inspections` report disputes.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE treaty_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    envoy INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    compliance_pct INTEGER NOT NULL CHECK(compliance_pct BETWEEN 0 AND 100),
    verdict TEXT NOT NULL CHECK(verdict IN ('upheld','strained','violated'))
);
CREATE INDEX tr_al_by_site_yr ON treaty_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TreatyAuditEntry:
    """Compact summary of a diplomatic treaty compliance audit."""
    compliance_pct: int
    verdict: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_treaty_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_bound = _has_table(db, 'boundary_inspections')
    for (site_id,) in sites:
        rng = rng_for(seed, 'treaty-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        envoy = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not envoy:
            continue
        pid = envoy[0]
        disputed = bool(
            has_bound
            and db.execute(
                "SELECT 1 FROM boundary_inspections WHERE settlement=? AND status='disputed' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        comp = max(10, min(100, 92 - rng.randrange(24) - (30 if disputed else 0)))
        if comp >= 72:
            verdict = 'upheld'
        elif comp >= 46:
            verdict = 'strained'
        else:
            verdict = 'violated'
        db.execute(
            '''INSERT INTO treaty_audit_logs(settlement,envoy,year,compliance_pct,verdict)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, comp, verdict),
        )


def step(world, year):
    if not rules.get(world.db, 'treaty-audits-enabled'):
        return
    _step_treaty_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display annual diplomatic treaty compliance audits."""
    for tid, site_id, pid, yr, comp, verdict in page_rows(
        db,
        '''SELECT id,settlement,envoy,year,compliance_pct,verdict
           FROM treaty_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'TreatyAudit #{tid} | site #{site_id} envoy #{pid} yr {yr} | '
            f'comp={comp}% ({verdict})'
        )
