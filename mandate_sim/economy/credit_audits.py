"""Credit exposure and solvency reserve audits across local settlements.

Implements Sections 027, 058, and 077 of the Mandate of Eternity specification:
- Logs `credit_audit_logs` recording integer coverage percentage (`0..100`)
  and ledger standing (`solvent`, `strained`, `defaulted`).
- Responds directly to `insurance_audit_logs` insolvency and
  `market_audit_logs` disorderly conditions.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE credit_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    auditor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    coverage_pct INTEGER NOT NULL CHECK(coverage_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('solvent','strained','defaulted'))
);
CREATE INDEX cr_al_by_site_yr ON credit_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class CreditAuditEntry:
    """Compact summary of a settlement credit exposure audit."""
    coverage_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_credit_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_ins = _has_table(db, 'insurance_audit_logs')
    has_mkt = _has_table(db, 'market_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'cr-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        auditor = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not auditor:
            continue
        pid = auditor[0]
        ins_bad = bool(
            has_ins
            and db.execute(
                "SELECT 1 FROM insurance_audit_logs WHERE settlement=? AND status='insolvent' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        mkt_bad = bool(
            has_mkt
            and db.execute(
                "SELECT 1 FROM market_audit_logs WHERE settlement=? AND status='disorderly' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (24 if ins_bad else 0) + (20 if mkt_bad else 0)
        cov = max(5, min(100, 88 - rng.randrange(24) - penalty))
        if cov >= 68:
            status = 'solvent'
        elif cov >= 42:
            status = 'strained'
        else:
            status = 'defaulted'
        db.execute(
            '''INSERT INTO credit_audit_logs
               (settlement,auditor,year,coverage_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, cov, status),
        )


def step(world, year):
    if not rules.get(world.db, 'credit-audits-enabled'):
        return
    _step_credit_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, cov, status in page_rows(
        db,
        '''SELECT id,settlement,auditor,year,coverage_pct,status
           FROM credit_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Credit #{aid} site #{site} auditor #{pid} yr {yr} '
            f'[{status}] | coverage {cov}%'
        )
