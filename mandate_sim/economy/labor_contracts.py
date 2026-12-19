"""Wage-backed employment contracts, daily capacity allocation, and payroll settlement.

Implements Sections 027, 053, 073, 077, and 094 of the Mandate of Eternity specification:
- Enforces non-overlapping active employment contracts per living worker so
  labor hours cannot be double-booked across competing employers.
- Ties annual wage payouts strictly to actual settlement treasury solvency and
  credits verified payments directly into `household_budgets.savings`.
- Suspends contracts safely when a settlement treasury cannot cover payroll,
  preserving contract history and worker records.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE labor_contracts(
    id INTEGER PRIMARY KEY,
    worker INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    role_kind TEXT NOT NULL CHECK(role_kind IN ('steward','mason','scribe','apothecary','guard','farmer')),
    started_year INTEGER NOT NULL,
    daily_hours INTEGER NOT NULL CHECK(daily_hours BETWEEN 2 AND 10),
    annual_wage INTEGER NOT NULL CHECK(annual_wage>0),
    paid_total INTEGER NOT NULL DEFAULT 0 CHECK(paid_total>=0),
    missed_payrolls INTEGER NOT NULL DEFAULT 0 CHECK(missed_payrolls>=0),
    contract_digest TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK(status IN ('active','suspended','ended'))
);
CREATE UNIQUE INDEX one_active_labor_contract ON labor_contracts(worker) WHERE status='active';
CREATE TABLE labor_payroll_entries(
    id INTEGER PRIMARY KEY,
    contract INTEGER NOT NULL REFERENCES labor_contracts(id),
    year INTEGER NOT NULL,
    wage_due INTEGER NOT NULL CHECK(wage_due>0),
    wage_paid INTEGER NOT NULL CHECK(wage_paid>=0),
    outcome TEXT NOT NULL CHECK(outcome IN ('paid','deferred','suspended')),
    CHECK(wage_paid<=wage_due)
);
CREATE INDEX lc_by_site ON labor_contracts(settlement,status,role_kind);
CREATE INDEX lpe_by_contract ON labor_payroll_entries(contract,year DESC,id DESC);
"""

ROLES = ('steward', 'mason', 'scribe', 'apothecary', 'guard', 'farmer')


@dataclass(frozen=True)
class PayrollResult:
    """Settlement result for a single annual wage cycle."""
    paid: int
    outcome: str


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


def _pick_role(db, worker, rng):
    if _has_table(db, 'education_records'):
        row = db.execute(
            'SELECT pathway FROM education_records WHERE person=? ORDER BY id DESC LIMIT 1',
            (worker,),
        ).fetchone()
        if row:
            pw = row[0]
            if pw == 'scholar':
                return 'scribe'
            if pw == 'steward':
                return 'steward'
            if pw == 'artisan':
                return 'mason'
    return ROLES[rng.randrange(len(ROLES))]


def _open_contracts(db, year, seed):
    """Enroll uncontracted adult residents into non-overlapping employment contracts."""
    workers = db.execute(
        '''SELECT p.id,p.home,p.realm FROM people p
           WHERE p.death IS NULL AND (?-p.birth)>=18
             AND NOT EXISTS (
                 SELECT 1 FROM labor_contracts lc WHERE lc.worker=p.id AND lc.status='active'
             )
           ORDER BY p.birth DESC,p.id LIMIT 20''',
        (year,),
    ).fetchall()
    for pid, site, realm in workers:
        rng = rng_for(seed, 'labor-open', pid, year)
        if rng.randrange(100) >= 35:
            continue
        role = _pick_role(db, pid, rng)
        hours = 6 + rng.randrange(3)
        wage = 4 + (hours // 2) + min(4, realm)
        digest = _digest({'w': pid, 's': site, 'r': role, 'y': year})
        db.execute(
            '''INSERT OR IGNORE INTO labor_contracts
               (worker,settlement,role_kind,started_year,daily_hours,annual_wage,contract_digest,status)
               VALUES(?,?,?,?,?,?,?,'active')''',
            (pid, site, role, year, hours, wage, digest),
        )


def _settle_payroll(db, year):
    """Pay active employment contracts strictly from available settlement treasury."""
    rows = db.execute(
        '''SELECT lc.id,lc.worker,lc.settlement,lc.annual_wage,lc.missed_payrolls,p.death
           FROM labor_contracts lc
           JOIN people p ON p.id=lc.worker
           WHERE lc.status='active'
           ORDER BY lc.id LIMIT 48'''
    ).fetchall()
    for cid, worker, site, wage, missed, death in rows:
        if death is not None:
            db.execute("UPDATE labor_contracts SET status='ended' WHERE id=?", (cid,))
            continue
        paid_ok = db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (wage, site, wage + 4),
        ).rowcount
        if paid_ok:
            res = PayrollResult(paid=wage, outcome='paid')
            db.execute(
                'UPDATE labor_contracts SET paid_total=paid_total+?,missed_payrolls=0 WHERE id=?',
                (wage, cid),
            )
            if _has_table(db, 'household_budgets'):
                db.execute(
                    'UPDATE household_budgets SET savings=savings+? WHERE head_person=?',
                    (wage, worker),
                )
        elif missed + 1 >= 2:
            res = PayrollResult(paid=0, outcome='suspended')
            db.execute(
                "UPDATE labor_contracts SET missed_payrolls=missed_payrolls+1,status='suspended' WHERE id=?",
                (cid,),
            )
        else:
            res = PayrollResult(paid=0, outcome='deferred')
            db.execute(
                'UPDATE labor_contracts SET missed_payrolls=missed_payrolls+1 WHERE id=?',
                (cid,),
            )
        db.execute(
            '''INSERT INTO labor_payroll_entries(contract,year,wage_due,wage_paid,outcome)
               VALUES(?,?,?,?,?)''',
            (cid, year, wage, res.paid, res.outcome),
        )


def step_labor(db, year, seed):
    """Open new employment contracts and settle annual wage payrolls."""
    _open_contracts(db, year, seed)
    _settle_payroll(db, year)


def step(world, year):
    if not rules.get(world.db, 'labor-contracts-enabled'):
        return
    step_labor(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active and recent wage-backed employment contracts."""
    for cid, worker, site, role, hrs, wage, paid, missed, status in page_rows(
        db,
        '''SELECT id,worker,settlement,role_kind,daily_hours,annual_wage,paid_total,missed_payrolls,status
           FROM labor_contracts ORDER BY started_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Contract #{cid} | w#{worker} site #{site} | {role} {hrs}h/d | '
            f'wage={wage} paid={paid} missed={missed} | {status}'
        )
