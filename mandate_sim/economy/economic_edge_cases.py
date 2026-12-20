"""Economic edge-case handler for insolvencies, restructurings, and barter logs.

Implements Section 77 of the Mandate of Eternity specification:
- Detects acute liquidity crises (very low settlement treasury or severely
  distressed `household_budgets`) and logs structured restructuring actions
  (`debt_haircut`, `emergency_barter`, `charity_bridge`, `treasury_freeze`).
- Keeps settlement balances strictly non-negative without silently wiping debt.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE insolvency_events(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    scope TEXT NOT NULL CHECK(scope IN ('settlement','household')),
    action TEXT NOT NULL CHECK(action IN ('debt_haircut','emergency_barter','charity_bridge','treasury_freeze')),
    amount_adjusted INTEGER NOT NULL DEFAULT 0 CHECK(amount_adjusted>=0),
    note TEXT NOT NULL
);
CREATE INDEX insolv_by_site ON insolvency_events(settlement,year DESC,id DESC);
-- A crisis is an observed condition, not an assertion that all residents
-- experience the same hardship.  The component scores make later recovery
-- and policy decisions traceable without deriving welfare from coin alone.
CREATE TABLE economic_crises(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('supply_shock','price_shock','debt_crisis','liquidity_crisis','compound')),
    severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 100),
    shortage_score INTEGER NOT NULL CHECK(shortage_score BETWEEN 0 AND 100),
    price_score INTEGER NOT NULL CHECK(price_score BETWEEN 0 AND 100),
    debt_score INTEGER NOT NULL CHECK(debt_score BETWEEN 0 AND 100),
    liquidity_score INTEGER NOT NULL CHECK(liquidity_score BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','recovering','resolved')),
    note TEXT NOT NULL, PRIMARY KEY(settlement,year)
);
CREATE TABLE crisis_responses(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('rationing','cash_relief','debt_forbearance','recovery')),
    budget INTEGER NOT NULL DEFAULT 0 CHECK(budget>=0), recipients INTEGER NOT NULL DEFAULT 0 CHECK(recipients>=0),
    note TEXT NOT NULL, UNIQUE(settlement,year,kind)
);
CREATE TABLE crisis_relief_payments(
    response INTEGER NOT NULL REFERENCES crisis_responses(id), budget INTEGER NOT NULL REFERENCES household_budgets(id),
    amount INTEGER NOT NULL CHECK(amount>0), PRIMARY KEY(response,budget)
);
CREATE INDEX crisis_history ON economic_crises(settlement,year DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _ensure_crisis_schema(db):
    """Add post-release crisis ledgers without requiring a save migration."""
    from mandate_sim.runtime.schema_migrations import execute_script
    execute_script(db, '''
    CREATE TABLE IF NOT EXISTS economic_crises(settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('supply_shock','price_shock','debt_crisis','liquidity_crisis','compound')), severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 100), shortage_score INTEGER NOT NULL CHECK(shortage_score BETWEEN 0 AND 100), price_score INTEGER NOT NULL CHECK(price_score BETWEEN 0 AND 100), debt_score INTEGER NOT NULL CHECK(debt_score BETWEEN 0 AND 100), liquidity_score INTEGER NOT NULL CHECK(liquidity_score BETWEEN 0 AND 100), status TEXT NOT NULL CHECK(status IN ('active','recovering','resolved')), note TEXT NOT NULL, PRIMARY KEY(settlement,year));
    CREATE TABLE IF NOT EXISTS crisis_responses(id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('rationing','cash_relief','debt_forbearance','recovery')), budget INTEGER NOT NULL DEFAULT 0 CHECK(budget>=0), recipients INTEGER NOT NULL DEFAULT 0 CHECK(recipients>=0), note TEXT NOT NULL, UNIQUE(settlement,year,kind));
    CREATE TABLE IF NOT EXISTS crisis_relief_payments(response INTEGER NOT NULL REFERENCES crisis_responses(id), budget INTEGER NOT NULL REFERENCES household_budgets(id), amount INTEGER NOT NULL CHECK(amount>0), PRIMARY KEY(response,budget));
    CREATE INDEX IF NOT EXISTS crisis_history ON economic_crises(settlement,year DESC);
    ''')


def _crisis_inputs(db, site, year):
    """Return independent physical-price-debt-liquidity stress measurements."""
    scarce = 0
    price = 0
    if _has_table(db, 'market_price_indices'):
        scarce = db.execute('''SELECT count(*) FROM market_price_indices
            WHERE settlement=? AND year=? AND state='scarce' ''', (site, year)).fetchone()[0]
    if _has_table(db, 'market_period_statistics'):
        row = db.execute('''SELECT coalesce(avg(max(0,fixed_basket_index-100)),0)
            FROM market_period_statistics WHERE settlement=? AND year=?''', (site, year)).fetchone()
        price = min(100, int(row[0] or 0))
    debt = 0
    if _has_table(db, 'household_budgets'):
        row = db.execute('''SELECT count(*),coalesce(avg(debt),0) FROM household_budgets
            WHERE settlement=? AND solvency='distressed' ''', (site,)).fetchone()
        debt = min(100, row[0] * 12 + int(row[1] or 0))
    treasury = db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?', (site,)).fetchone()
    liquidity = min(100, max(0, 25 - (treasury[0] if treasury else 0)) * 4)
    return min(100, scarce * 20), price, debt, liquidity


def _record_crises_and_response(db, year):
    """Record crises and make only funded, targeted relief transfers.

    Rationing is a dated priority policy; it does not invent stock.  Cash aid
    debits the settlement treasury and credits named household balances in the
    same boundary, while physical procurement remains with market/freight.
    """
    if not _has_table(db, 'settlement_economy'):
        return
    for (site,) in db.execute('SELECT settlement FROM settlement_economy ORDER BY settlement').fetchall():
        shortage, price, debt, liquidity = _crisis_inputs(db, site, year)
        severity = max(shortage, price, debt, liquidity)
        prior = db.execute('''SELECT severity FROM economic_crises WHERE settlement=?
                              ORDER BY year DESC LIMIT 1''', (site,)).fetchone()
        if severity < 18:
            if prior and prior[0] >= 18:
                db.execute('''INSERT INTO economic_crises VALUES(?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(settlement,year) DO UPDATE SET severity=excluded.severity,status=excluded.status,note=excluded.note''',
                    (site, year, 'supply_shock', max(1, severity), shortage, price, debt, liquidity, 'resolved', 'Stress indicators returned below intervention threshold.'))
                db.execute('''INSERT OR IGNORE INTO crisis_responses(settlement,year,kind,note)
                              VALUES(?,?, 'recovery','Crisis monitoring retained; no new transfer is implied.')''', (site, year))
            continue
        signals = sum(v >= 18 for v in (shortage, price, debt, liquidity))
        kind = 'compound' if signals > 1 else ('supply_shock' if shortage >= 18 else 'price_shock' if price >= 18 else 'debt_crisis' if debt >= 18 else 'liquidity_crisis')
        status = 'recovering' if prior and severity < prior[0] else 'active'
        db.execute('''INSERT INTO economic_crises VALUES(?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(settlement,year) DO UPDATE SET kind=excluded.kind,severity=excluded.severity,
            shortage_score=excluded.shortage_score,price_score=excluded.price_score,debt_score=excluded.debt_score,
            liquidity_score=excluded.liquidity_score,status=excluded.status,note=excluded.note''',
            (site, year, kind, severity, shortage, price, debt, liquidity, status,
             'Measured from recorded scarcity, fixed-basket prices, distressed debt, and treasury liquidity.'))
        if shortage >= 18:
            db.execute('''INSERT OR IGNORE INTO crisis_responses(settlement,year,kind,note)
                          VALUES(?,?, 'rationing','Priority allocation declared; it neither creates nor transfers goods.')''', (site, year))
        if debt >= 18:
            db.execute('''INSERT OR IGNORE INTO crisis_responses(settlement,year,kind,note)
                          VALUES(?,?, 'debt_forbearance','Debt collection is deprioritized; principal remains recorded.')''', (site, year))
        if not _has_table(db, 'household_budgets') or severity < 30:
            continue
        treasury = db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?', (site,)).fetchone()[0]
        reserve = 6
        aid_pool = min(max(0, treasury - reserve), max(0, severity // 8))
        if aid_pool <= 0:
            continue
        existing = db.execute("SELECT id FROM crisis_responses WHERE settlement=? AND year=? AND kind='cash_relief'", (site, year)).fetchone()
        if existing:
            response = existing[0]
        else:
            response = db.execute('''INSERT INTO crisis_responses(settlement,year,kind,budget,note)
                VALUES(?,?, 'cash_relief',?,'Treasury-funded emergency aid to recorded distressed households.')''',
                (site, year, aid_pool)).lastrowid
        recipients = db.execute('''SELECT id FROM household_budgets WHERE settlement=? AND solvency='distressed'
            ORDER BY debt DESC,id LIMIT 6''', (site,)).fetchall()
        if not recipients:
            continue
        paid = 0
        for index, (bid,) in enumerate(recipients):
            amount = min(aid_pool - paid, max(1, aid_pool // len(recipients)))
            if amount <= 0:
                break
            inserted = db.execute('INSERT OR IGNORE INTO crisis_relief_payments VALUES(?,?,?)', (response, bid, amount)).rowcount
            if inserted:
                db.execute('UPDATE household_budgets SET savings=savings+? WHERE id=?', (amount, bid))
                paid += amount
        if paid:
            db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (paid, site))
            db.execute('UPDATE crisis_responses SET budget=?,recipients=? WHERE id=?', (paid, len(recipients), response))


def step_edge_cases(db, year):
    """Detect acute economic stress and apply bounded, auditable restructurings."""
    _ensure_crisis_schema(db)
    _record_crises_and_response(db, year)
    poor_sites = db.execute(
        '''SELECT settlement,treasury FROM settlement_economy
           WHERE treasury<=2 ORDER BY settlement LIMIT 10'''
    ).fetchall()
    for site, treas in poor_sites:
        already = db.execute(
            '''SELECT 1 FROM insolvency_events
               WHERE settlement=? AND year=? AND scope='settlement' LIMIT 1''',
            (site, year),
        ).fetchone()
        if already:
            continue
        db.execute(
            '''INSERT INTO insolvency_events
               (settlement,year,scope,action,amount_adjusted,note)
               VALUES(?,?,'settlement','treasury_freeze',?,?)''',
            (site, year, treas, f'Treasury depleted ({treas}); non-essential spend paused.'),
        )

    if _has_table(db, 'household_budgets'):
        distressed = db.execute(
            '''SELECT id,settlement,debt FROM household_budgets
               WHERE solvency='distressed' AND debt>=24 ORDER BY debt DESC LIMIT 8'''
        ).fetchall()
        for bid, site, debt in distressed:
            cut = max(2, debt // 4)
            new_debt = max(0, debt - cut)
            db.execute(
                'UPDATE household_budgets SET debt=? WHERE id=?',
                (new_debt, bid),
            )
            db.execute(
                '''INSERT INTO insolvency_events
                   (settlement,year,scope,action,amount_adjusted,note)
                   VALUES(?,?,'household','debt_haircut',?,?)''',
                (site, year, cut, f'Restructured household budget #{bid}: -{cut} debt.'),
            )


def step(world, year):
    if not rules.get(world.db, 'economic-edge-cases-enabled'):
        return
    step_edge_cases(world.db, year)


def inspect(db, page=1):
    for eid, site, yr, scope, act, amt, note in page_rows(
        db,
        '''SELECT id,settlement,year,scope,action,amount_adjusted,note
           FROM insolvency_events ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Insolv #{eid} site #{site} yr {yr} [{scope}/{act}] '
            f'| adj {amt} | {note}'
        )
    if _has_table(db, 'economic_crises'):
        print('Recorded economic crises (measured indicators, not welfare claims):')
        for site, year, kind, severity, shortage, price, debt, liquidity, status in page_rows(
            db, '''SELECT settlement,year,kind,severity,shortage_score,price_score,debt_score,
                          liquidity_score,status FROM economic_crises
                   ORDER BY year DESC,severity DESC,settlement''', (), page
        ):
            print(f'Crisis yr {year} site #{site} [{kind}/{status}] severity {severity} '
                  f'| shortage {shortage}, prices {price}, debt {debt}, liquidity {liquidity}')
    if _has_table(db, 'crisis_responses'):
        print('Crisis responses (rationing does not create stock):')
        for site, year, kind, budget, recipients, note in page_rows(
            db, '''SELECT settlement,year,kind,budget,recipients,note FROM crisis_responses
                   ORDER BY year DESC,id DESC''', (), page
        ):
            print(f'Response yr {year} site #{site} {kind} | funds {budget} | recipients {recipients} | {note}')
