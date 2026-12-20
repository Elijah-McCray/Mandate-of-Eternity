"""Registered legacy wills, trusts, manuscript release conditions, and post-mortem execution.

Implements Section 088 of the Mandate of Eternity specification:
- Records explicit `legacy_wills` (`bequest`, `manuscript_release`,
  `research_stewardship`, `trust_fund`) authored while living.
- Executes registered wills idempotently when the testator dies
  (`people.death IS NOT NULL`), verifying that beneficiaries are living and
  transferring available savings without erasing historical will records.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.economy import person_cash
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE legacy_wills(
    id INTEGER PRIMARY KEY,
    testator INTEGER NOT NULL REFERENCES people(id),
    beneficiary INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    will_kind TEXT NOT NULL CHECK(will_kind IN ('bequest','manuscript_release','research_stewardship','trust_fund')),
    registered_year INTEGER NOT NULL,
    executed_year INTEGER,
    amount_allocated INTEGER NOT NULL DEFAULT 0 CHECK(amount_allocated>=0),
    status TEXT NOT NULL CHECK(status IN ('registered','executed','lapsed')),
    CHECK(testator<>beneficiary)
);
CREATE INDEX lw_by_status ON legacy_wills(status,registered_year DESC,id DESC);
CREATE INDEX lw_by_testator ON legacy_wills(testator);
"""

KINDS = ('bequest', 'manuscript_release', 'research_stewardship', 'trust_fund')


@dataclass(frozen=True)
class WillExecutionSummary:
    """Compact outcome summary for post-mortem will execution."""
    executed: int
    lapsed: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _register_wills(db, year, seed):
    candidates = db.execute(
        '''SELECT p.id,p.home,p.realm FROM people p
           WHERE p.death IS NULL AND (?-p.birth)>=30
             AND NOT EXISTS (
                 SELECT 1 FROM legacy_wills lw WHERE lw.testator=p.id AND lw.status='registered'
             )
           ORDER BY p.realm DESC,p.birth,p.id LIMIT 16''',
        (year,),
    ).fetchall()
    for tid, site_id, realm in candidates:
        rng = rng_for(seed, 'will-reg', tid, year)
        if rng.randrange(100) >= 24:
            continue
        ben = db.execute(
            '''SELECT id FROM people
               WHERE home=? AND death IS NULL AND id<>?
               ORDER BY birth DESC,id LIMIT 1''',
            (site_id, tid),
        ).fetchone()
        if not ben:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        amt = (4 + min(12, realm * 2)) if kind in ('bequest', 'trust_fund') else 0
        db.execute(
            '''INSERT INTO legacy_wills
               (testator,beneficiary,settlement,will_kind,registered_year,amount_allocated,status)
               VALUES(?,?,?,?,?,?,'registered')''',
            (tid, ben[0], site_id, kind, year, amt),
        )


def _execute_wills(db, year):
    rows = db.execute(
        '''SELECT lw.id,lw.testator,lw.beneficiary,lw.will_kind,lw.amount_allocated,
                  t.death,b.death
           FROM legacy_wills lw
           JOIN people t ON t.id=lw.testator
           JOIN people b ON b.id=lw.beneficiary
           WHERE lw.status='registered' AND t.death IS NOT NULL
           ORDER BY lw.id'''
    ).fetchall()
    has_hb = _has_table(db, 'household_budgets')
    executed = 0
    lapsed = 0
    for wid, tid, ben_id, kind, amt, t_death, b_death in rows:
        # The testament can distribute only the portion not owed to creditors.
        budget = db.execute('SELECT debt FROM household_budgets WHERE head_person=?', (tid,)).fetchone() if has_hb else None
        outstanding = db.execute("SELECT coalesce(sum(balance_due),0) FROM loan_contracts WHERE borrower=? AND status IN ('active','defaulted')",(tid,)).fetchone()[0]
        available = max(0, person_cash.estate_balance(db,tid) - (budget[0] if budget else 0) - outstanding)
        if b_death is not None or (amt and (available < amt or not person_cash.debit_estate(db, tid, amt))):
            db.execute(
                "UPDATE legacy_wills SET status='lapsed',executed_year=? WHERE id=?",
                (year, wid),
            )
            lapsed += 1
            continue
        if amt and not person_cash.credit(db,ben_id,amt,year=year,source=f'Will #{wid}'):
            raise ValueError('Will beneficiary has no account')
        db.execute(
            "UPDATE legacy_wills SET status='executed',executed_year=? WHERE id=?",
            (year, wid),
        )
        executed += 1
    return WillExecutionSummary(executed, lapsed)


def step(world, year):
    if not rules.get(world.db, 'legacy-wills-enabled'):
        return
    _execute_wills(world.db, year)
    _register_wills(world.db, year, world.seed)


def inspect(db, page=1):
    """Display registered, executed, and lapsed legacy wills and trusts."""
    for wid, tid, ben_id, site_id, kind, ry, ey, amt, status in page_rows(
        db,
        '''SELECT id,testator,beneficiary,settlement,will_kind,registered_year,executed_year,amount_allocated,status
           FROM legacy_wills ORDER BY status='registered' DESC,id DESC''',
        (),
        page,
    ):
        ex = str(ey) if ey is not None else '-'
        print(
            f'Will #{wid} | #{tid}->#{ben_id} (site #{site_id}) | {kind} | '
            f'amt {amt} | reg {ry} exec {ex} | {status}'
        )
