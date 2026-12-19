"""Bounded loan contracts, deterministic interest accrual, repayment schedules, and defaults.

Implements Sections 027 and 077 of the Mandate of Eternity specification:
- Records explicit loan contracts (`loan_contracts`) with integer principal,
  bounded annual interest rate (basis points), maturity year, and lender/borrower
  counterparties.
- Accrues interest deterministically using integer arithmetic (never floats),
  collects repayments strictly from `household_budgets.savings`, and resolves
  matured unpaid loans as explicit `defaulted` or `written_off` records.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE loan_contracts(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    borrower INTEGER NOT NULL REFERENCES people(id),
    lender_org INTEGER REFERENCES organizations(id),
    issued_year INTEGER NOT NULL,
    maturity_year INTEGER NOT NULL,
    principal INTEGER NOT NULL CHECK(principal>0),
    interest_bps INTEGER NOT NULL CHECK(interest_bps BETWEEN 0 AND 2500),
    balance_due INTEGER NOT NULL CHECK(balance_due>=0),
    paid_total INTEGER NOT NULL DEFAULT 0 CHECK(paid_total>=0),
    missed_cycles INTEGER NOT NULL DEFAULT 0 CHECK(missed_cycles>=0),
    status TEXT NOT NULL CHECK(status IN ('active','repaid','defaulted','written_off')),
    CHECK(maturity_year>issued_year)
);
CREATE TABLE loan_payments(
    id INTEGER PRIMARY KEY,
    loan INTEGER NOT NULL REFERENCES loan_contracts(id),
    year INTEGER NOT NULL,
    interest_accrued INTEGER NOT NULL DEFAULT 0 CHECK(interest_accrued>=0),
    payment_amount INTEGER NOT NULL DEFAULT 0 CHECK(payment_amount>=0),
    balance_after INTEGER NOT NULL CHECK(balance_after>=0),
    outcome TEXT NOT NULL CHECK(outcome IN ('paid','partial','missed','repaid','defaulted','written_off'))
);
CREATE INDEX lc_by_site_status ON loan_contracts(settlement,status,id);
CREATE INDEX lp_by_loan ON loan_payments(loan,year DESC,id DESC);
"""


@dataclass(frozen=True)
class LoanStepSummary:
    """Compact outcome summary for one annual loan-ledger pass."""
    repaid: int
    defaulted: int
    written_off: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _issue_loans(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    has_se = _has_table(db, 'settlement_economy')
    for (site_id,) in sites:
        active_cnt = db.execute(
            "SELECT count(*) FROM loan_contracts WHERE settlement=? AND status='active'",
            (site_id,),
        ).fetchone()[0]
        if active_cnt >= 2:
            continue
        rng = rng_for(seed, 'loan-issue', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        borrower = db.execute(
            '''SELECT p.id FROM people p
               WHERE p.home=? AND p.death IS NULL AND (?-p.birth)>=18
                 AND NOT EXISTS (
                     SELECT 1 FROM loan_contracts l WHERE l.borrower=p.id AND l.status='active'
                 )
               ORDER BY p.id DESC LIMIT 1''',
            (site_id, year),
        ).fetchone()
        if not borrower:
            continue
        principal = 8 + rng.randrange(17)
        if has_se:
            debited = db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                (principal, site_id, principal + 8),
            ).rowcount
            if not debited:
                continue
        org_row = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site_id,),
        ).fetchone()
        rate_bps = 400 + rng.randrange(8) * 100
        term = 4 + rng.randrange(6)
        db.execute(
            '''INSERT INTO loan_contracts
               (settlement,borrower,lender_org,issued_year,maturity_year,principal,interest_bps,balance_due,status)
               VALUES(?,?,?,?,?,?,?,?,'active')''',
            (site_id, borrower[0], org_row[0] if org_row else None, year, year + term, principal, rate_bps, principal),
        )


def _service_loans(db, year):
    rows = db.execute(
        '''SELECT l.id,l.settlement,l.borrower,l.maturity_year,l.interest_bps,
                  l.balance_due,l.paid_total,l.missed_cycles,p.death
           FROM loan_contracts l
           JOIN people p ON p.id=l.borrower
           WHERE l.status='active'
           ORDER BY l.id LIMIT 48'''
    ).fetchall()
    has_hb = _has_table(db, 'household_budgets')
    has_se = _has_table(db, 'settlement_economy')
    repaid = 0
    defaulted = 0
    written_off = 0
    for lid, site_id, borrower, mat_y, bps, bal, paid_total, missed, death in rows:
        if death is not None:
            db.execute("UPDATE loan_contracts SET status='written_off' WHERE id=?", (lid,))
            db.execute(
                '''INSERT INTO loan_payments(loan,year,interest_accrued,payment_amount,balance_after,outcome)
                   VALUES(?,?,0,0,?,'written_off')''',
                (lid, year, bal),
            )
            written_off += 1
            continue
        interest = (bal * bps) // 10000
        if bal > 0 and interest == 0 and bps > 0:
            interest = 1
        owed = bal + interest
        target_pay = max(1, owed // max(1, mat_y - year + 1))
        pay = 0
        if has_hb:
            row = db.execute(
                'SELECT savings FROM household_budgets WHERE person=?', (borrower,)
            ).fetchone()
            if row and row[0] > 0:
                pay = min(owed, target_pay, row[0])
                db.execute(
                    'UPDATE household_budgets SET savings=savings-? WHERE person=? AND savings>=?',
                    (pay, borrower, pay),
                )
        if pay > 0 and has_se:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (pay, site_id),
            )
        after = max(0, owed - pay)
        new_paid = paid_total + pay
        new_missed = missed + (1 if pay == 0 else 0)
        if after == 0:
            status = 'repaid'
            outcome = 'repaid'
            repaid += 1
        elif new_missed >= 3 or (year >= mat_y and after > 0):
            status = 'defaulted'
            outcome = 'defaulted'
            defaulted += 1
        elif pay >= target_pay:
            status = 'active'
            outcome = 'paid'
        elif pay > 0:
            status = 'active'
            outcome = 'partial'
        else:
            status = 'active'
            outcome = 'missed'
        db.execute(
            '''UPDATE loan_contracts
               SET balance_due=?,paid_total=?,missed_cycles=?,status=? WHERE id=?''',
            (after, new_paid, new_missed, status, lid),
        )
        db.execute(
            '''INSERT INTO loan_payments(loan,year,interest_accrued,payment_amount,balance_after,outcome)
               VALUES(?,?,?,?,?,?)''',
            (lid, year, interest, pay, after, outcome),
        )
    return LoanStepSummary(repaid, defaulted, written_off)


def step(world, year):
    if not rules.get(world.db, 'loan-ledger-enabled'):
        return
    _service_loans(world.db, year)
    _issue_loans(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active, repaid, and defaulted loan contracts."""
    for lid, site_id, borrower, iy, my, prin, bps, bal, paid, status in page_rows(
        db,
        '''SELECT id,settlement,borrower,issued_year,maturity_year,principal,interest_bps,balance_due,paid_total,status
           FROM loan_contracts ORDER BY status='defaulted' DESC,status='active' DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Loan #{lid} | site #{site_id} | borrower #{borrower} | yr {iy}-{my} | '
            f'prin {prin} ({bps/100:.1f}%) | bal {bal} paid {paid} | {status}'
        )
