"""Bridge and ferry tollbox reconciliation audits and shortfall tracking.

Implements Sections 026, 027, and 076 of the Mandate of Eternity specification:
- Logs `toll_audit_logs` reconciling expected vs collected tolls from
  `crossing_bridges` and `ferry_crossings`.
- Records audit outcome (`balanced`, `shortage`, `exempt_heavy`).
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE toll_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    auditor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    expected_toll INTEGER NOT NULL CHECK(expected_toll>=0),
    collected_toll INTEGER NOT NULL CHECK(collected_toll>=0),
    status TEXT NOT NULL CHECK(status IN ('balanced','shortage','exempt_heavy'))
);
CREATE INDEX tal_by_site_yr ON toll_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TollAuditEntry:
    """Compact summary of a tollbox reconciliation audit."""
    expected_toll: int
    collected_toll: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_toll_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_bridges = _has_table(db, 'crossing_bridges')
    has_ferries = _has_table(db, 'ferry_crossings')
    for (site_id,) in sites:
        rng = rng_for(seed, 'toll-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        aud = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not aud:
            continue
        pid = aud[0]
        closed = bool(
            has_bridges
            and db.execute(
                "SELECT 1 FROM crossing_bridges WHERE settlement=? AND status='closed' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        suspended = bool(
            has_ferries
            and db.execute(
                "SELECT 1 FROM ferry_crossings WHERE settlement=? AND status='suspended' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        expected = 20 + rng.randrange(40)
        if closed or suspended:
            collected = max(0, expected // 2)
            status = 'shortage'
        elif rng.randrange(100) < 22:
            collected = max(0, (expected * 75) // 100)
            status = 'exempt_heavy'
        else:
            collected = expected
            status = 'balanced'
        db.execute(
            '''INSERT INTO toll_audit_logs(settlement,auditor,year,expected_toll,collected_toll,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, expected, collected, status),
        )


def step(world, year):
    if not rules.get(world.db, 'toll-audits-enabled'):
        return
    _step_toll_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display bridge and ferry tollbox reconciliation audits."""
    for tid, site_id, pid, yr, exp, coll, status in page_rows(
        db,
        '''SELECT id,settlement,auditor,year,expected_toll,collected_toll,status
           FROM toll_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'TollAudit #{tid} | site #{site_id} auditor #{pid} yr {yr} | '
            f'coll={coll}/{exp} ({status})'
        )
