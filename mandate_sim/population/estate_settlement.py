"""Post-mortem estate probate, creditor-first debt settlement, and heir ledger.

Implements Sections 010, 053, 073, and 077 of the Mandate of Eternity specification:
- Opens one immutable probate case per deceased household head without deleting
  historical `people` rows, genealogies, or prior budgets.
- Settles creditors from available savings first, records unrecovered shortfall as
  written-off probate loss, and distributes net residue strictly to living
  biological children or spouse-free surviving household heads.
- Preserves a SHA-256 probate digest and itemized ledger entries for auditability.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.economy import person_cash
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE estate_probate_cases(
    id INTEGER PRIMARY KEY,
    deceased INTEGER NOT NULL UNIQUE REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    gross_savings INTEGER NOT NULL DEFAULT 0 CHECK(gross_savings>=0),
    gross_debt INTEGER NOT NULL DEFAULT 0 CHECK(gross_debt>=0),
    debt_paid INTEGER NOT NULL DEFAULT 0 CHECK(debt_paid>=0),
    debt_written_off INTEGER NOT NULL DEFAULT 0 CHECK(debt_written_off>=0),
    distributed_residue INTEGER NOT NULL DEFAULT 0 CHECK(distributed_residue>=0),
    heirs_count INTEGER NOT NULL DEFAULT 0 CHECK(heirs_count>=0),
    case_digest TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK(status IN ('settled','insolvent','no_heirs')),
    CHECK(debt_paid+debt_written_off=gross_debt),
    CHECK(debt_paid+distributed_residue<=gross_savings)
);
CREATE TABLE estate_probate_entries(
    id INTEGER PRIMARY KEY,
    probate_case INTEGER NOT NULL REFERENCES estate_probate_cases(id),
    entry_kind TEXT NOT NULL CHECK(entry_kind IN ('creditor_paid','debt_writeoff','heir_share','civic_escheat')),
    recipient_person INTEGER REFERENCES people(id),
    amount INTEGER NOT NULL CHECK(amount>=0),
    detail TEXT NOT NULL
);
CREATE INDEX epc_by_site ON estate_probate_cases(settlement,opened_year DESC,id DESC);
CREATE INDEX epc_by_status ON estate_probate_cases(status,opened_year DESC);
CREATE INDEX epe_by_case ON estate_probate_entries(probate_case,id);
"""

# Late escrow refunds and other receipts are not a second probate case and
# must not mutate the original immutable probate summary/digest.
SUPPLEMENTAL_SCHEMA = """
CREATE TABLE estate_supplemental_receipts(
    id INTEGER PRIMARY KEY, probate_case INTEGER NOT NULL REFERENCES estate_probate_cases(id),
    received_year INTEGER NOT NULL, amount INTEGER NOT NULL CHECK(amount>0), source TEXT NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id)
);
CREATE TABLE estate_supplemental_distributions(
    receipt INTEGER NOT NULL REFERENCES estate_supplemental_receipts(id),
    recipient_person INTEGER REFERENCES people(id), amount INTEGER NOT NULL CHECK(amount>0)
);
CREATE INDEX estate_supplemental_by_case ON estate_supplemental_receipts(probate_case,received_year,id);
"""


def settle_late_receipt(db, deceased, amount, year, source):
    """Distribute a new receipt against an already-closed estate, once."""
    case = db.execute('SELECT id,settlement FROM estate_probate_cases WHERE deceased=?',(deceased,)).fetchone()
    if case is None:
        return False
    cid,site=case
    receipt=db.execute('INSERT INTO estate_supplemental_receipts(probate_case,received_year,amount,source,settlement) VALUES(?,?,?,?,?)',
                       (cid,year,amount,source,site)).lastrowid
    heirs=_living_heirs(db,deceased)
    if heirs:
        base,remainder=divmod(amount,len(heirs))
        for index,person in enumerate(heirs):
            share=base+(index<remainder)
            if not share:
                continue
            if not person_cash.credit(db,person,share):
                raise ValueError('Supplemental receipt has no living recipient')
            db.execute('INSERT INTO estate_supplemental_distributions VALUES(?,?,?)',(receipt,person,share))
    else:
        if not db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',(amount,site)).rowcount:
            raise ValueError('Supplemental receipt has no site recipient')
        db.execute('INSERT INTO estate_supplemental_distributions VALUES(?,NULL,?)',(receipt,amount))
    return True


@dataclass(frozen=True)
class ProbateSummary:
    """Balanced reconciliation of a single deceased head's estate."""
    debt_paid: int
    debt_written_off: int
    residue: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _digest(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def _living_heirs(db, deceased_id):
    return [
        r[0]
        for r in db.execute(
            '''SELECT id FROM people
               WHERE death IS NULL AND (mother=? OR father=?)
               ORDER BY birth ASC,id''',
            (deceased_id, deceased_id),
        ).fetchall()
    ]


def _compute_probate(savings, debt, heirs_count):
    paid = min(savings, debt)
    written_off = max(0, debt - paid)
    residue = max(0, savings - paid)
    if written_off > 0:
        status = 'insolvent'
    elif residue > 0 and heirs_count == 0:
        status = 'no_heirs'
    else:
        status = 'settled'
    return ProbateSummary(
        debt_paid=paid,
        debt_written_off=written_off,
        residue=residue,
        status=status,
    )


def step_probate(db, year):
    """Settle newly deceased household heads with balanced probate accounting."""
    if not _has_table(db, 'household_budgets'):
        return
    # Reconcile actual cash that old versions left behind after a probate was
    # closed. Historical probate claims/digests remain unchanged.
    for person,amount in db.execute('''SELECT e.deceased,coalesce(b.savings,0)+coalesce(s.amount,0)
        FROM estate_probate_cases e LEFT JOIN household_budgets b ON b.head_person=e.deceased
        LEFT JOIN personal_savings s ON s.person=e.deceased
        WHERE coalesce(b.savings,0)+coalesce(s.amount,0)>0 ORDER BY e.id''').fetchall():
        db.execute('UPDATE household_budgets SET savings=0 WHERE head_person=?',(person,))
        db.execute('UPDATE personal_savings SET amount=0 WHERE person=?',(person,))
        settle_late_receipt(db,person,amount,year,'Reconciled cash remaining after historical probate')
    cases = db.execute(
        '''SELECT hb.id,p.id,coalesce(hb.settlement,p.home),coalesce(hb.savings,0)+coalesce(ps.amount,0),coalesce(hb.debt,0)
           FROM people p LEFT JOIN household_budgets hb ON hb.head_person=p.id
           LEFT JOIN personal_savings ps ON ps.person=p.id
           WHERE p.death IS NOT NULL AND (hb.id IS NOT NULL OR coalesce(ps.amount,0)>0)
             AND coalesce(hb.settlement,p.home) IS NOT NULL
             AND NOT EXISTS (
                 SELECT 1 FROM estate_probate_cases epc WHERE epc.deceased=p.id
             )
           ORDER BY p.death,p.id'''
    ).fetchall()
    for budget_id, deceased_id, site, savings, debt in cases:
        savings = max(0, savings)
        debt = max(0, debt)
        heirs = _living_heirs(db, deceased_id)
        summary = _compute_probate(savings, debt, len(heirs))
        digest = _digest({
            'deceased': deceased_id,
            'year': year,
            'savings': savings,
            'debt': debt,
            'heirs': heirs,
        })
        cur = db.execute(
            '''INSERT OR IGNORE INTO estate_probate_cases
               (deceased,settlement,opened_year,gross_savings,gross_debt,debt_paid,
                debt_written_off,distributed_residue,heirs_count,case_digest,status)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            (
                deceased_id, site, year, savings, debt, summary.debt_paid,
                summary.debt_written_off, summary.residue, len(heirs), digest, summary.status,
            ),
        )
        if not cur.rowcount:
            continue
        cid = cur.lastrowid
        if summary.debt_paid > 0:
            db.execute(
                '''INSERT INTO estate_probate_entries(probate_case,entry_kind,recipient_person,amount,detail)
                   VALUES(?,'creditor_paid',NULL,?,?)''',
                (cid, summary.debt_paid, f'Settled {summary.debt_paid} debt from savings.'),
            )
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (summary.debt_paid, site),
            )
        if summary.debt_written_off > 0:
            db.execute(
                '''INSERT INTO estate_probate_entries(probate_case,entry_kind,recipient_person,amount,detail)
                   VALUES(?,'debt_writeoff',NULL,?,?)''',
                (cid, summary.debt_written_off, f'Wrote off unrecoverable debt {summary.debt_written_off}.'),
            )
        if summary.residue > 0:
            if heirs:
                per_heir = summary.residue // len(heirs)
                rem = summary.residue % len(heirs)
                for idx, heir_id in enumerate(heirs):
                    share = per_heir + (1 if idx == 0 else 0) * rem
                    db.execute(
                        '''INSERT INTO estate_probate_entries(probate_case,entry_kind,recipient_person,amount,detail)
                           VALUES(?,'heir_share',?,?,?)''',
                        (cid, heir_id, share, f'Distributed {share} residue to heir #{heir_id}.'),
                    )
                    if not person_cash.credit(db, heir_id, share):
                        raise ValueError(f'Missing estate recipient #{heir_id}')
            else:
                db.execute(
                    '''INSERT INTO estate_probate_entries(probate_case,entry_kind,recipient_person,amount,detail)
                       VALUES(?,'civic_escheat',NULL,?,?)''',
                    (cid, summary.residue, f'No living heirs; {summary.residue} escheated to site #{site}.'),
                )
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                    (summary.residue, site),
                )
        db.execute(
            'UPDATE household_budgets SET savings=0,debt=0 WHERE id=?',
            (budget_id,),
        )
        db.execute('UPDATE personal_savings SET amount=0 WHERE person=?',(deceased_id,))


def step(world, year):
    if not rules.get(world.db, 'estate-settlement-enabled'):
        return
    step_probate(world.db, year)


def inspect(db, page=1):
    """Display recent estate probate settlements."""
    for cid, dec, site, yr, sav, debt, paid, wo, res, status in page_rows(
        db,
        '''SELECT id,deceased,settlement,opened_year,gross_savings,gross_debt,
                  debt_paid,debt_written_off,distributed_residue,status
           FROM estate_probate_cases ORDER BY opened_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Probate #{cid} | deceased #{dec} site #{site} yr {yr} | '
            f'sav={sav} debt={debt} paid={paid} wo={wo} res={res} | {status}'
        )
