"""Mutual guild and caravan risk-sharing insurance pools and solvency-capped claims.

Implements Sections 027, 058, and 077 of the Mandate of Eternity specification:
- Models explicit `insurance_pools` funded by member premiums debited from
  `household_budgets.savings` rather than inventing free bailouts.
- Pays `insurance_claims` strictly from live pool reserves, logging `paid`,
  `partial`, or `denied_insolvent` outcomes transparently.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE insurance_pools(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    pool_kind TEXT NOT NULL CHECK(pool_kind IN ('caravan','harvest','workshop','fire')),
    reserve_balance INTEGER NOT NULL DEFAULT 0 CHECK(reserve_balance>=0),
    premium_rate INTEGER NOT NULL CHECK(premium_rate>0),
    member_count INTEGER NOT NULL DEFAULT 0 CHECK(member_count>=0),
    status TEXT NOT NULL CHECK(status IN ('solvent','strained','insolvent')),
    updated_year INTEGER NOT NULL
);
CREATE TABLE insurance_claims(
    id INTEGER PRIMARY KEY,
    pool INTEGER NOT NULL REFERENCES insurance_pools(id),
    claimant INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    amount_claimed INTEGER NOT NULL CHECK(amount_claimed>0),
    amount_paid INTEGER NOT NULL CHECK(amount_paid>=0 AND amount_paid<=amount_claimed),
    outcome TEXT NOT NULL CHECK(outcome IN ('paid','partial','denied_insolvent'))
);
CREATE INDEX ip_by_status ON insurance_pools(status,reserve_balance DESC);
CREATE INDEX ic_by_pool_yr ON insurance_claims(pool,year DESC,id DESC);
"""

KINDS = ('caravan', 'harvest', 'workshop', 'fire')


@dataclass(frozen=True)
class ClaimResult:
    """Compact summary of a solvency-capped insurance payout."""
    paid: int
    outcome: str


def _status_for(reserve):
    if reserve <= 0:
        return 'insolvent'
    if reserve < 10:
        return 'strained'
    return 'solvent'


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_pools(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    has_hb = _has_table(db, 'household_budgets')
    for (site_id,) in sites:
        row = db.execute(
            'SELECT id,reserve_balance,premium_rate,member_count FROM insurance_pools WHERE settlement=?',
            (site_id,),
        ).fetchone()
        rng = rng_for(seed, 'ins-pool', site_id, year)
        if not row:
            kind = KINDS[rng.randrange(len(KINDS))]
            prem = 2 + rng.randrange(3)
            cur = db.execute(
                '''INSERT INTO insurance_pools
                   (settlement,pool_kind,reserve_balance,premium_rate,member_count,status,updated_year)
                   VALUES(?,?,0,?,0,'insolvent',?)''',
                (site_id, kind, prem, year),
            )
            row = (cur.lastrowid, 0, prem, 0)
        pid, reserve, prem, members = row
        # Collect premiums from willing solvent households.
        collected = 0
        members_this_year = []
        if has_hb:
            payers = db.execute(
                '''SELECT b.head_person FROM household_budgets b JOIN people p ON p.id=b.head_person
                   WHERE p.home=? AND p.death IS NULL AND b.savings>=?
                   ORDER BY b.savings DESC,b.head_person LIMIT 4''',
                (site_id, prem + 4),
            ).fetchall()
            for (person_id,) in payers:
                if db.execute(
                    'UPDATE household_budgets SET savings=savings-? WHERE head_person=? AND savings>=?',
                    (prem, person_id, prem),
                ).rowcount:
                    collected += prem
                    members_this_year.append(person_id)
            members = len(members_this_year)
        reserve += collected
        # Process occasional damage claim strictly capped by live reserve balance.
        if members_this_year and rng.randrange(100) < 28:
            claimant = (members_this_year[rng.randrange(len(members_this_year))],)
            if claimant:
                claimed = 4 + rng.randrange(12)
                paid = min(claimed, reserve)
                reserve -= paid
                if paid >= claimed:
                    outcome = 'paid'
                elif paid > 0:
                    outcome = 'partial'
                else:
                    outcome = 'denied_insolvent'
                db.execute(
                    '''INSERT INTO insurance_claims(pool,claimant,year,amount_claimed,amount_paid,outcome)
                       VALUES(?,?,?,?,?,?)''',
                    (pid, claimant[0], year, claimed, paid, outcome),
                )
                if has_hb and paid > 0:
                    db.execute(
                        'UPDATE household_budgets SET savings=savings+? WHERE head_person=?',
                        (paid, claimant[0]),
                    )
        db.execute(
            '''UPDATE insurance_pools
               SET reserve_balance=?,member_count=?,status=?,updated_year=? WHERE id=?''',
            (reserve, members, _status_for(reserve), year, pid),
        )


def step(world, year):
    if not rules.get(world.db, 'insurance-pools-enabled'):
        return
    _step_pools(world.db, year, world.seed)


def inspect(db, page=1):
    """Display mutual insurance pools, reserves, and solvency status."""
    for pid, site_id, kind, bal, prem, mem, status, yr in page_rows(
        db,
        '''SELECT id,settlement,pool_kind,reserve_balance,premium_rate,member_count,status,updated_year
           FROM insurance_pools ORDER BY status='insolvent' DESC,reserve_balance DESC,id''',
        (),
        page,
    ):
        print(
            f'Pool #{pid} | site #{site_id} ({kind}) | reserve {bal} | '
            f'prem {prem} | members {mem} | {status} (yr {yr})'
        )
