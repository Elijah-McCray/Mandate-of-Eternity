"""Mutual insurance pool reserve audits tracking claim pressure and solvency.

Implements Sections 027, 058, and 077 of the Mandate of Eternity specification:
- Logs `insurance_audit_logs` recording integer reserve coverage (`0..100`)
  and pool solvency (`adequate`, `strained`, `insolvent`).
- Responds directly to `caravan_audit_logs` raids and `fire_watch_logs`
  blaze incidents.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE insurance_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    actuary INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    coverage_pct INTEGER NOT NULL CHECK(coverage_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('adequate','strained','insolvent'))
);
CREATE INDEX in_al_by_site_yr ON insurance_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class InsuranceAuditEntry:
    """Compact summary of a mutual insurance pool reserve audit."""
    coverage_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_insurance_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_car = _has_table(db, 'caravan_audit_logs')
    has_fire = _has_table(db, 'fire_watch_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'ins-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        act = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not act:
            continue
        pid = act[0]
        raided = bool(
            has_car
            and db.execute(
                "SELECT 1 FROM caravan_audit_logs WHERE settlement=? AND status='raided' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        blaze = bool(
            has_fire
            and db.execute(
                "SELECT 1 FROM fire_watch_logs WHERE settlement=? AND status='blaze' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if raided else 0) + (24 if blaze else 0)
        cov = max(5, min(100, 92 - rng.randrange(22) - penalty))
        if cov >= 68:
            status = 'adequate'
        elif cov >= 42:
            status = 'strained'
        else:
            status = 'insolvent'
        db.execute(
            '''INSERT INTO insurance_audit_logs(settlement,actuary,year,coverage_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, cov, status),
        )


def step(world, year):
    if not rules.get(world.db, 'insurance-audits-enabled'):
        return
    _step_insurance_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display mutual insurance pool reserve and solvency audits."""
    for iid, site_id, pid, yr, cov, status in page_rows(
        db,
        '''SELECT id,settlement,actuary,year,coverage_pct,status
           FROM insurance_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'InsuranceAudit #{iid} | site #{site_id} actuary #{pid} yr {yr} | '
            f'coverage={cov}% ({status})'
        )
