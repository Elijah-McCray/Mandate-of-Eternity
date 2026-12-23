"""Public relief fund solvency and disbursement integrity audits.

Implements Sections 027, 059, and 076 of the Mandate of Eternity specification:
- Logs `relief_fund_audits` recording integer solvency percentage (`0..100`)
  and fund standing (`funded`, `tight`, `insolvent`).
- Responds directly to `relief_audit_logs` diverted/shortfall outcomes and
  `tax_remittance_logs` under-remittances.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE relief_fund_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    bursar INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    solvency_pct INTEGER NOT NULL CHECK(solvency_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('funded','tight','insolvent'))
);
CREATE INDEX rf_al_by_site_yr ON relief_fund_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ReliefFundAuditEntry:
    """Compact summary of a public relief fund solvency audit."""
    solvency_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_relief_fund_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_rel = _has_table(db, 'relief_audit_logs')
    has_tax = _has_table(db, 'tax_remittance_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'rf-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        bur = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not bur:
            continue
        pid = bur[0]
        rel_bad = bool(
            has_rel
            and db.execute(
                "SELECT 1 FROM relief_audit_logs WHERE settlement=? AND status IN ('shortfall','diverted') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        tax_short = bool(
            has_tax
            and db.execute(
                'SELECT 1 FROM tax_remittance_logs WHERE settlement=? AND amount_paid < assessed_due AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (24 if rel_bad else 0) + (20 if tax_short else 0)
        solv = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if solv >= 68:
            status = 'funded'
        elif solv >= 42:
            status = 'tight'
        else:
            status = 'insolvent'
        db.execute(
            '''INSERT INTO relief_fund_audits
               (settlement,bursar,year,solvency_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, solv, status),
        )


def step(world, year):
    if not rules.get(world.db, 'relief-fund-audits-enabled'):
        return
    _step_relief_fund_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, solv, status in page_rows(
        db,
        '''SELECT id,settlement,bursar,year,solvency_pct,status
           FROM relief_fund_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ReliefFund #{aid} site #{site} bursar #{pid} yr {yr} '
            f'[{status}] | solvency {solv}%'
        )
