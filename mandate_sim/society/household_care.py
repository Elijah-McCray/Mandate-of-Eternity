"""Household dependent care, elder support, tuition sponsorship, and budget shortfalls.

Implements Sections 010, 053, and 073 of the Mandate of Eternity specification:
- Records explicit recurring `household_obligations` (`dependent_care`,
  `elder_support`, `tuition_sponsorship`, `hearth_upkeep`) tied to living
  sponsors and beneficiaries.
- Debits annual fulfillment strictly from `household_budgets.savings` when
  available and logs unmet shortfalls transparently without inventing wealth.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE household_obligations(
    id INTEGER PRIMARY KEY,
    sponsor INTEGER NOT NULL REFERENCES people(id),
    beneficiary INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    obligation_kind TEXT NOT NULL CHECK(obligation_kind IN ('dependent_care','elder_support','tuition_sponsorship','hearth_upkeep')),
    annual_cost INTEGER NOT NULL CHECK(annual_cost>0),
    started_year INTEGER NOT NULL,
    shortfall_streak INTEGER NOT NULL DEFAULT 0 CHECK(shortfall_streak>=0),
    status TEXT NOT NULL CHECK(status IN ('active','strained','fulfilled','ended')),
    CHECK(sponsor<>beneficiary)
);
CREATE TABLE household_obligation_logs(
    id INTEGER PRIMARY KEY,
    obligation INTEGER NOT NULL REFERENCES household_obligations(id),
    year INTEGER NOT NULL,
    amount_due INTEGER NOT NULL CHECK(amount_due>0),
    amount_paid INTEGER NOT NULL CHECK(amount_paid>=0 AND amount_paid<=amount_due),
    outcome TEXT NOT NULL CHECK(outcome IN ('paid','shortfall','ended'))
);
CREATE INDEX ho_by_sponsor_status ON household_obligations(sponsor,status);
CREATE INDEX hol_by_obl ON household_obligation_logs(obligation,year DESC,id DESC);
"""

KINDS = (
    ('dependent_care', 2),
    ('elder_support', 3),
    ('tuition_sponsorship', 3),
    ('hearth_upkeep', 2),
)


@dataclass(frozen=True)
class CareStepSummary:
    """Compact summary of annual household obligation payouts."""
    paid: int
    shortfall: int
    ended: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _open_obligations(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        pair = db.execute(
            '''SELECT id FROM people
               WHERE home=? AND death IS NULL
               ORDER BY birth,id LIMIT 2''',
            (site_id,),
        ).fetchall()
        if len(pair) < 2:
            continue
        sponsor, beneficiary = pair[0][0], pair[1][0]
        if sponsor == beneficiary:
            continue
        exists = db.execute(
            '''SELECT 1 FROM household_obligations
               WHERE sponsor=? AND beneficiary=? AND status IN ('active','strained') LIMIT 1''',
            (sponsor, beneficiary),
        ).fetchone()
        if exists:
            continue
        rng = rng_for(seed, 'hh-obl-open', sponsor, beneficiary, year)
        if rng.randrange(100) >= 25:
            continue
        kind, cost = KINDS[rng.randrange(len(KINDS))]
        db.execute(
            '''INSERT INTO household_obligations
               (sponsor,beneficiary,settlement,obligation_kind,annual_cost,started_year,shortfall_streak,status)
               VALUES(?,?,?,?,?,?,0,'active')''',
            (sponsor, beneficiary, site_id, kind, cost, year),
        )


def _settle_obligations(db, year):
    rows = db.execute(
        '''SELECT ho.id,ho.sponsor,ho.annual_cost,ho.shortfall_streak,s.death,b.death
           FROM household_obligations ho
           JOIN people s ON s.id=ho.sponsor
           JOIN people b ON b.id=ho.beneficiary
           WHERE ho.status IN ('active','strained')
           ORDER BY ho.id LIMIT 48'''
    ).fetchall()
    has_hb = _has_table(db, 'household_budgets')
    paid_cnt = 0
    short_cnt = 0
    ended_cnt = 0
    for oid, sponsor, cost, streak, s_death, b_death in rows:
        if s_death is not None or b_death is not None:
            db.execute("UPDATE household_obligations SET status='ended' WHERE id=?", (oid,))
            db.execute(
                '''INSERT INTO household_obligation_logs(obligation,year,amount_due,amount_paid,outcome)
                   VALUES(?,?,?,0,'ended')''',
                (oid, year, cost),
            )
            ended_cnt += 1
            continue
        paid = False
        if has_hb:
            paid = bool(
                db.execute(
                    'UPDATE household_budgets SET savings=savings-? WHERE head_person=? AND savings>=?',
                    (cost, sponsor, cost),
                ).rowcount
            )
        if paid:
            db.execute(
                "UPDATE household_obligations SET shortfall_streak=0,status='active' WHERE id=?",
                (oid,),
            )
            db.execute(
                '''INSERT INTO household_obligation_logs(obligation,year,amount_due,amount_paid,outcome)
                   VALUES(?,?,?,?,'paid')''',
                (oid, year, cost, cost),
            )
            paid_cnt += 1
        else:
            new_streak = streak + 1
            new_status = 'strained' if new_streak >= 2 else 'active'
            db.execute(
                'UPDATE household_obligations SET shortfall_streak=?,status=? WHERE id=?',
                (new_streak, new_status, oid),
            )
            db.execute(
                '''INSERT INTO household_obligation_logs(obligation,year,amount_due,amount_paid,outcome)
                   VALUES(?,?,?,0,'shortfall')''',
                (oid, year, cost),
            )
            short_cnt += 1
    return CareStepSummary(paid_cnt, short_cnt, ended_cnt)


def step(world, year):
    if not rules.get(world.db, 'household-care-enabled'):
        return
    _settle_obligations(world.db, year)
    _open_obligations(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active, strained, and ended household care obligations."""
    for oid, sp, ben, site_id, kind, cost, streak, status in page_rows(
        db,
        '''SELECT id,sponsor,beneficiary,settlement,obligation_kind,annual_cost,shortfall_streak,status
           FROM household_obligations ORDER BY status='strained' DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Obligation #{oid} | #{sp}->#{ben} (site #{site_id}) | {kind} '
            f'cost {cost}/yr | streak {streak} | {status}'
        )
