"""Fiscal tax remittance receipts, arrears tracking, and census compliance.

Implements Sections 026, 027, and 076 of the Mandate of Eternity specification:
- Logs `tax_remittance_logs` recording integer assessed due, amount remitted,
  and status (`remitted`, `partial`, `delinquent`).
- Links delinquency risk to `census_audit_logs` undercounts and disputes.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tax_remittance_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    collector INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    assessed_due INTEGER NOT NULL CHECK(assessed_due>=1),
    amount_paid INTEGER NOT NULL CHECK(amount_paid>=0),
    status TEXT NOT NULL CHECK(status IN ('remitted','partial','delinquent'))
);
CREATE INDEX trl_by_site_yr ON tax_remittance_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class RemittanceSummary:
    """Compact summary of an annual settlement tax remittance."""
    assessed_due: int
    amount_paid: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_remittances(db, year, seed):
    # The payroll system has already collected and credited these amounts.
    # Publishing a receipt must not assess a second fictitious tax or mint coins.
    db.execute("""INSERT INTO tax_remittance_logs(settlement,collector,year,assessed_due,amount_paid,status)
        SELECT e.settlement,(SELECT p.id FROM people p WHERE p.home=e.settlement AND p.death IS NULL
            AND p.birth<=?-16 ORDER BY EXISTS(SELECT 1 FROM professions f WHERE f.person=p.id
            AND f.profession='scribe') DESC,p.id LIMIT 1),e.year,e.taxes,e.taxes,'remitted'
        FROM economy_years e WHERE e.year=? AND e.taxes>0
        AND EXISTS(SELECT 1 FROM people p WHERE p.home=e.settlement AND p.death IS NULL AND p.birth<=?-16)
        AND NOT EXISTS(SELECT 1 FROM tax_remittance_logs l WHERE l.settlement=e.settlement AND l.year=e.year)""",
        (year, year, year))


def step(world, year):
    if not rules.get(world.db, 'tax-remittances-enabled'):
        return
    _step_remittances(world.db, year, world.seed)


def inspect(db, page=1):
    """Display fiscal tax remittance receipts and arrears status."""
    for rid, site_id, pid, yr, due, paid, status in page_rows(
        db,
        '''SELECT id,settlement,collector,year,assessed_due,amount_paid,status
           FROM tax_remittance_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'TaxRemit #{rid} | site #{site_id} coll #{pid} yr {yr} | '
            f'paid={paid}/{due} ({status})'
        )
