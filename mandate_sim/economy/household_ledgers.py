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


def _event(db, budget, year, kind, amount, note):
    if amount:
        db.execute('INSERT INTO household_budget_events(budget,year,kind,amount,note) VALUES(?,?,?,?,?)',
                   (budget, year, kind, amount, note))


def step_budgets(db, year, seed):
    """Fund discretionary accounts from real household or personal cash.

    Core payroll already accounts for dependents, basic upkeep and taxes.
    This secondary budget records additional maintenance, study and ritual
    dues, with municipal receipts, real relief, and explicit shortfall claims.
    Historical account balances are preserved rather than rebased.
    """
    if not _has_table(db, 'settlement_economy'):
        return
    db.execute('''CREATE TABLE IF NOT EXISTS household_wage_periods(
        year INTEGER NOT NULL, household INTEGER NOT NULL REFERENCES households(id),
        wages INTEGER NOT NULL, dependents INTEGER NOT NULL, tax INTEGER NOT NULL,
        PRIMARY KEY(year,household))''')
    db.execute('''INSERT OR IGNORE INTO household_budgets
        (settlement,head_person,updated_year,income,upkeep_spend,study_spend,
         ritual_spend,savings,debt,solvency)
        SELECT p.home,p.id,?-1,0,0,0,0,0,0,'balanced'
        FROM households h JOIN people p ON p.id=h.steward
        WHERE h.dissolved IS NULL AND p.death IS NULL AND p.home IS NOT NULL''', (year,))
    db.execute('''INSERT OR IGNORE INTO household_budgets
        (settlement,head_person,updated_year,income,upkeep_spend,study_spend,
         ritual_spend,savings,debt,solvency)
        SELECT p.home,p.id,?-1,0,0,0,0,0,0,'balanced'
        FROM personal_savings s JOIN people p ON p.id=s.person
        WHERE s.amount>=20 AND p.death IS NULL AND (?-p.birth)>=18 AND p.home IS NOT NULL''', (year, year))
    rows = db.execute('''SELECT b.id,p.home,p.id,b.savings,b.debt,p.realm,
             h.id,coalesce(h.savings,0),coalesce(w.wages-w.tax-w.dependents*2,0),
             coalesce(s.amount,0),e.pathway
        FROM household_budgets b JOIN people p ON p.id=b.head_person
        LEFT JOIN households h ON h.steward=p.id AND h.dissolved IS NULL
        LEFT JOIN household_wage_periods w ON w.household=h.id AND w.year=?
        LEFT JOIN personal_savings s ON s.person=p.id
        LEFT JOIN education_records e ON e.person=p.id
        WHERE p.death IS NULL AND b.updated_year<? AND p.home IS NOT NULL
        ORDER BY b.id''', (year, year)).fetchall()
    modifiers = {}
    for bid, site, pid, savings, debt, realm, household, family_cash, disposable_wage, personal, career in rows:
        rng = rng_for(seed, 'hh-budget', bid, year)
        if site not in modifiers:
            modifiers[site] = _site_modifiers(db, site)
        upkeep_relief, charity, rites = modifiers[site]
        # Transfer actual savings, not a second salary. Reserve a buffer in
        # the family account; legitimate wage surplus sets the allocation.
        income = 0
        if household is not None:
            income = min(max(0, family_cash-4), max(0,disposable_wage)//2 + max(0,family_cash-20)//10)
            if income and not db.execute('UPDATE households SET savings=savings-? WHERE id=? AND savings>=?',
                                         (income, household, income)).rowcount:
                income = 0
        elif personal>12:
            income = min(personal-12, max(1,personal//10))
            if not db.execute('UPDATE personal_savings SET amount=amount-? WHERE person=? AND amount>=?',
                              (income,pid,income)).rowcount:
                income = 0
        savings += income
        source = f'household #{household}' if household is not None else f'personal savings #{pid}'
        _event(db,bid,year,'surplus_saved',income,f'Transferred existing cash from {source}.')
        upkeep_due = max(0, 2 + rng.randrange(3) - upkeep_relief)
        study_due = 2 if (realm >= 1 or career in ('scholar','artisan') or rng.randrange(100) < 35) else 0
        ritual_due = 1 if (rites or rng.randrange(100) < 40) else 0
        due = upkeep_due+study_due+ritual_due
        # Outstanding household obligations and optional expenses share the
        # same wallet; no savings cap silently destroys an existing balance.
        repay = min(debt,max(0,savings-due))
        if repay:
            savings -= repay
            debt -= repay
            db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (repay,site))
            _event(db,bid,year,'debt_repaid',repay,'Repaid existing municipal household obligations.')
        if charity and savings<due:
            fund = db.execute("SELECT fund FROM charity_halls WHERE settlement=? AND status='active'", (site,)).fetchone()
            aid = min(3,due-savings,fund[0]) if fund else 0
            if aid and db.execute("UPDATE charity_halls SET fund=fund-?,status=CASE WHEN fund=? THEN 'empty' ELSE status END WHERE settlement=? AND fund>=?",
                                  (aid,aid,site,aid)).rowcount:
                savings += aid
                _event(db,bid,year,'relief_received',aid,'Cash transferred from the charity-hall fund.')
        # Necessary maintenance may be performed on credit, but optional
        # study or ritual services cannot be recorded as purchased unfunded.
        credit_due = min(max(0,upkeep_due-savings),max(0,300-debt))
        if credit_due and db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                                    (credit_due,site,credit_due+6)).rowcount:
            savings += credit_due
            debt += credit_due
            _event(db,bid,year,'debt_taken',credit_due,'Municipal advance for necessary maintenance.')
        upkeep = min(savings,upkeep_due)
        savings -= upkeep
        study = min(savings,study_due)
        savings -= study
        ritual = min(savings,ritual_due)
        savings -= ritual
        paid = upkeep+study+ritual
        if paid and not db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',(paid,site)).rowcount:
            raise ValueError(f'Missing municipal budget recipient #{site}')
        if debt>=10 or upkeep<upkeep_due:
            solvency='distressed'
        elif debt>0 or savings<=3 or paid<due:
            solvency='tight'
        elif savings>=24 and income>paid:
            solvency='surplus'
        else:
            solvency='balanced'
        db.execute('''UPDATE household_budgets SET settlement=?,updated_year=?,income=?,upkeep_spend=?,
                   study_spend=?,ritual_spend=?,savings=?,debt=?,solvency=? WHERE id=?''',
                   (site,year,income,upkeep,study,ritual,savings,debt,solvency,bid))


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
