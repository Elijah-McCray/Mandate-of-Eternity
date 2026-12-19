"""Household budgets, daily routine spend categories, and solvency tracking.

Implements Section 073 of the Mandate of Eternity specification:
- Models annual household cashflows: income, food/shelter upkeep, schooling/
  apprenticeship dues, ritual/festival expenses, savings, and debt.
- Grounds buffers in local `granary_ledgers`, `charity_halls`, and
  `artisan_apprenticeships` where installed.
- Records itemized distress events when households slip into deficit.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE household_budgets(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    head_person INTEGER NOT NULL UNIQUE REFERENCES people(id),
    updated_year INTEGER NOT NULL,
    income INTEGER NOT NULL CHECK(income>=0),
    upkeep_spend INTEGER NOT NULL CHECK(upkeep_spend>=0),
    study_spend INTEGER NOT NULL DEFAULT 0 CHECK(study_spend>=0),
    ritual_spend INTEGER NOT NULL DEFAULT 0 CHECK(ritual_spend>=0),
    savings INTEGER NOT NULL DEFAULT 10 CHECK(savings>=0),
    debt INTEGER NOT NULL DEFAULT 0 CHECK(debt>=0),
    solvency TEXT NOT NULL CHECK(solvency IN ('surplus','balanced','tight','distressed'))
);
CREATE TABLE household_budget_events(
    id INTEGER PRIMARY KEY,
    budget INTEGER NOT NULL REFERENCES household_budgets(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('surplus_saved','debt_taken','relief_received','debt_repaid')),
    amount INTEGER NOT NULL CHECK(amount>=0),
    note TEXT NOT NULL
);
CREATE INDEX hh_budgets_by_site ON household_budgets(settlement,solvency);
CREATE INDEX hh_events_by_budget ON household_budget_events(budget,year DESC,id DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _site_modifiers(db, settlement):
    """Return (upkeep_relief, charity_available, has_rites) for a settlement."""
    upkeep_relief = 0
    if _has_table(db, 'granary_ledgers'):
        row = db.execute(
            "SELECT 1 FROM granary_ledgers WHERE settlement=? AND status='stocked' LIMIT 1",
            (settlement,),
        ).fetchone()
        if row:
            upkeep_relief = 2
    charity = False
    if _has_table(db, 'charity_halls'):
        charity = bool(
            db.execute(
                "SELECT 1 FROM charity_halls WHERE settlement=? AND status='active' LIMIT 1",
                (settlement,),
            ).fetchone()
        )
    rites = False
    if _has_table(db, 'lineage_rites'):
        rites = bool(
            db.execute(
                "SELECT 1 FROM lineage_rites WHERE settlement=? AND status='kept' LIMIT 1",
                (settlement,),
            ).fetchone()
        )
    scarcity_surcharge = 0
    if _has_table(db, 'market_price_indices'):
        row = db.execute(
            '''SELECT count(*) FROM market_price_indices
               WHERE settlement=? AND state='scarce'
                 AND year=(SELECT max(year) FROM market_price_indices WHERE settlement=?)''',
            (settlement, settlement),
        ).fetchone()
        scarcity_surcharge = min(4, row[0] if row else 0)
    tech_relief = 0
    if _has_table(db, 'tech_adoptions'):
        trow = db.execute(
            "SELECT count(*) FROM tech_adoptions WHERE settlement=? AND status IN ('spreading','standard')",
            (settlement,),
        ).fetchone()
        tech_relief = min(3, trow[0] if trow else 0)
    return upkeep_relief + tech_relief - scarcity_surcharge, charity, rites


def step_budgets(db, year, seed):
    """Enroll living household heads and reconcile annual income vs expenses."""
    candidates = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL AND (?-birth)>=22
             AND NOT EXISTS (SELECT 1 FROM household_budgets b WHERE b.head_person=people.id)
           ORDER BY realm DESC,birth ASC,id LIMIT 12''',
        (year,),
    ).fetchall()
    for pid, site, realm in candidates:
        base_inc = 10 + realm * 4
        db.execute(
            '''INSERT OR IGNORE INTO household_budgets
               (settlement,head_person,updated_year,income,upkeep_spend,study_spend,
                ritual_spend,savings,debt,solvency)
               VALUES(?,?,?,?,6,1,1,12,0,'balanced')''',
            (site, pid, year, base_inc),
        )

    rows = db.execute(
        '''SELECT b.id,b.settlement,b.head_person,b.savings,b.debt,p.realm,p.death
           FROM household_budgets b JOIN people p ON p.id=b.head_person
           ORDER BY b.id LIMIT 60'''
    ).fetchall()
    for bid, site, pid, savings, debt, realm, death in rows:
        if death is not None:
            continue
        rng = rng_for(seed, 'hh-budget', bid, year)
        upkeep_relief, charity, rites = _site_modifiers(db, site)

        career_bonus = 0
        if _has_table(db, 'education_records'):
            erow = db.execute(
                'SELECT pathway FROM education_records WHERE person=?', (pid,)
            ).fetchone()
            if erow:
                career_bonus = {
                    'scholar': 4,
                    'artisan': 3,
                    'steward': 3,
                    'cultivator': 2,
                }.get(erow[0], 0)
        income = max(4, 9 + realm * 4 + career_bonus + rng.randint(-3, 5))
        upkeep = max(4, 8 + rng.randint(-1, 3) - upkeep_relief)
        study = 2 if (realm >= 1 or rng.randrange(100) < 35) else 0
        ritual = 1 if (rites or rng.randrange(100) < 40) else 0
        net = income - (upkeep + study + ritual)

        if net > 0:
            if debt > 0:
                repay = min(debt, net)
                debt -= repay
                net -= repay
                db.execute(
                    '''INSERT INTO household_budget_events(budget,year,kind,amount,note)
                       VALUES(?,?,'debt_repaid',?,'Repaid household obligations from surplus.')''',
                    (bid, year, repay),
                )
            if net > 0:
                savings = min(500, savings + net)
                db.execute(
                    '''INSERT INTO household_budget_events(budget,year,kind,amount,note)
                       VALUES(?,?,'surplus_saved',?,'Net annual surplus added to savings.')''',
                    (bid, year, net),
                )
        elif net < 0:
            shortfall = -net
            if savings >= shortfall:
                savings -= shortfall
            else:
                remaining = shortfall - savings
                savings = 0
                if charity and remaining >= 1:
                    aid = min(remaining, 3)
                    remaining -= aid
                    db.execute(
                        '''INSERT INTO household_budget_events(budget,year,kind,amount,note)
                           VALUES(?,?,'relief_received',?,'Charity hall covered partial deficit.')''',
                        (bid, year, aid),
                    )
                if remaining > 0:
                    debt = min(300, debt + remaining)
                    db.execute(
                        '''INSERT INTO household_budget_events(budget,year,kind,amount,note)
                           VALUES(?,?,'debt_taken',?,'Shortfall recorded as household debt.')''',
                        (bid, year, remaining),
                    )

        if debt >= 10:
            solvency = 'distressed'
        elif debt > 0 or savings <= 3:
            solvency = 'tight'
        elif savings >= 24 and net >= 2:
            solvency = 'surplus'
        else:
            solvency = 'balanced'

        db.execute(
            '''UPDATE household_budgets
               SET updated_year=?,income=?,upkeep_spend=?,study_spend=?,ritual_spend=?,
                   savings=?,debt=?,solvency=?
               WHERE id=?''',
            (year, income, upkeep, study, ritual, savings, debt, solvency, bid),
        )


def step(world, year):
    if not rules.get(world.db, 'household-ledgers-enabled'):
        return
    step_budgets(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for bid, site, pid, yr, inc, upk, sav, debt, solv in page_rows(
        db,
        '''SELECT id,settlement,head_person,updated_year,income,upkeep_spend,savings,debt,solvency
           FROM household_budgets ORDER BY debt DESC,savings DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Budget #{bid} head #{pid} site #{site} [{solv}] yr {yr} '
            f'| inc {inc} upk {upk} | sav {sav} debt {debt}'
        )
