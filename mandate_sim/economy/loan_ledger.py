"""Bounded loan contracts, deterministic interest accrual, repayment schedules, and defaults.

Implements Sections 027 and 077 of the Mandate of Eternity specification:
- Records explicit loan contracts (`loan_contracts`) with integer principal,
  bounded annual interest rate (basis points), maturity year, and lender/borrower
  counterparties.
- Accrues interest deterministically using integer arithmetic (never floats),
    collects repayments from the borrower's wallet or actual deceased estate, and resolves
  matured unpaid loans as explicit `defaulted` or `written_off` records.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.economy import person_cash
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

# Older contracts cannot prove that principal reached the borrower. Only
# actually funded new contracts receive a disbursement record.
DISBURSEMENT_SCHEMA = """
CREATE TABLE loan_disbursements(
    loan INTEGER PRIMARY KEY REFERENCES loan_contracts(id),
    year INTEGER NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>0),
    budget INTEGER NOT NULL REFERENCES household_budgets(id)
);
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
    if not _has_table(db, 'settlement_economy') or not _has_table(db, 'household_budgets'):
        return
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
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
            '''SELECT p.id,b.id FROM household_budgets b JOIN people p ON p.id=b.head_person
               WHERE p.home=? AND p.death IS NULL AND (?-p.birth)>=18
                 AND NOT EXISTS (
                     SELECT 1 FROM loan_contracts l WHERE l.borrower=p.id AND l.status='active'
                 )
               ORDER BY b.savings,p.id LIMIT 1''',
            (site_id, year),
        ).fetchone()
        if not borrower:
            continue
        principal = 8 + rng.randrange(17)
        debited = db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (principal, site_id, principal + 8),
        ).rowcount
        if not debited:
            continue
        if not person_cash.credit(db, borrower[0], principal):
            raise ValueError('Loan principal has no recipient account')
        rate_bps = 400 + rng.randrange(8) * 100
        term = 4 + rng.randrange(6)
        contract = db.execute(
            '''INSERT INTO loan_contracts
               (settlement,borrower,lender_org,issued_year,maturity_year,principal,interest_bps,balance_due,status)
               VALUES(?,?,?,?,?,?,?,?,'active')''',
            (site_id, borrower[0], None, year, year + term, principal, rate_bps, principal),
        )
        db.execute('INSERT INTO loan_disbursements VALUES(?,?,?,?)', (contract.lastrowid,year,principal,borrower[1]))


def _service_loans(db, year):
    rows = db.execute(
        '''SELECT l.id,l.settlement,l.borrower,l.maturity_year,l.interest_bps,
                  l.balance_due,l.paid_total,l.missed_cycles
           FROM loan_contracts l
           JOIN people p ON p.id=l.borrower
           WHERE l.status='active' AND p.death IS NULL AND l.issued_year<?
             AND NOT EXISTS(SELECT 1 FROM loan_payments lp WHERE lp.loan=l.id AND lp.year=?)
           ORDER BY l.id''', (year, year)
    ).fetchall()
    has_hb = _has_table(db, 'household_budgets')
    has_se = _has_table(db, 'settlement_economy')
    repaid = 0
    defaulted = 0
    written_off = 0
    for lid, site_id, borrower, mat_y, bps, bal, paid_total, missed in rows:
        interest = (bal * bps) // 10000
        if bal > 0 and interest == 0 and bps > 0:
            interest = 1
        owed = bal + interest
        target_pay = max(1, owed // max(1, mat_y - year + 1))
        pay = 0
        if has_hb and has_se:
            pay = min(owed, target_pay, person_cash.balance(db, borrower))
            if pay and not person_cash.debit(db, borrower, pay):
                pay = 0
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


def settle_deceased_loans(db, year):
    """Honor open and previously defaulted claims before testamentary gifts.

    Called after escrow refunds, using both existing cash ledgers. Default
    does not erase the creditor's claim, and closed write-offs stay closed.
    Earlier claims have deterministic priority when estate assets are scarce.
    """
    rows=db.execute('''SELECT l.id,l.settlement,l.borrower,l.balance_due
        FROM loan_contracts l JOIN people p ON p.id=l.borrower
        WHERE l.status IN ('active','defaulted') AND p.death IS NOT NULL
        ORDER BY l.borrower,l.issued_year,l.id''').fetchall()
    repaid=written_off=0
    for lid,site,borrower,balance in rows:
        payment=min(balance,person_cash.estate_balance(db,borrower))
        if payment:
            if not person_cash.debit_estate(db,borrower,payment):
                raise ValueError('Estate loan debit could not be settled')
            if not db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                              (payment,site)).rowcount:
                raise ValueError('Estate loan has no municipal creditor account')
        after=balance-payment
        status='written_off' if after else 'repaid'
        db.execute('UPDATE loan_contracts SET balance_due=?,paid_total=paid_total+?,status=? WHERE id=?',
                   (after,payment,status,lid))
        db.execute('''INSERT INTO loan_payments(loan,year,interest_accrued,payment_amount,balance_after,outcome)
            VALUES(?,?,0,?,?,?)''',(lid,year,payment,after,status))
        written_off+=bool(after)
        repaid+=not after
    return LoanStepSummary(repaid,0,written_off)


def step(world, year):
    _service_loans(world.db, year)
    if not rules.get(world.db, 'loan-ledger-enabled'):
        return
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
