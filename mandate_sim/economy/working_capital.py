"""Workshop credit backed by guild or town funds, with signed payments."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE working_loans(
    id INTEGER PRIMARY KEY, trade INTEGER NOT NULL REFERENCES household_trades(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), guild INTEGER REFERENCES guilds(id),
    issued INTEGER NOT NULL, due INTEGER NOT NULL, principal INTEGER NOT NULL CHECK(principal>0),
    fee INTEGER NOT NULL CHECK(fee>=0), remaining INTEGER NOT NULL CHECK(remaining>=0),
    closed INTEGER, outcome TEXT CHECK(outcome IN ('paid','written off')),
    CHECK(remaining<=principal+fee)
);
CREATE UNIQUE INDEX one_working_loan ON working_loans(trade) WHERE closed IS NULL;
CREATE INDEX working_loan_due ON working_loans(due,id) WHERE closed IS NULL;
CREATE TABLE working_loan_payments(
    loan INTEGER NOT NULL REFERENCES working_loans(id), year INTEGER NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>0), PRIMARY KEY(loan,year)
);
"""


def lender(db, sid):
    """Lender.

    Parameters: db, sid.
    """
    guild = db.execute('''SELECT
        id,
        treasury
    FROM guilds WHERE settlement=? AND profession='artisan'
        AND closed IS NULL AND treasury>=24 ORDER BY id LIMIT 1''', (sid,)).fetchone()
    if guild:
        return guild
    funds = db.execute(
        'SELECT treasury FROM settlement_economy WHERE settlement=?', (sid,)).fetchone()[0]
    return None, funds


def issue(db, year):
    """Issue.

    Parameters: db, year.
    """
    applicants = db.execute('''SELECT
        t.id,
        t.household,
        t.proprietor,
        t.settlement,
        h.savings,
        t.level
    FROM household_trades t JOIN households h ON h.id=t.household JOIN settlements s ON s.id=t.settlement
        WHERE t.closed IS NULL AND t.opened<=?-2 AND h.savings BETWEEN 3 AND 14 AND s.shortage=0
            AND (t.id+?)%5=0
            AND EXISTS (SELECT 1 FROM trade_production p WHERE p.trade=t.id)
            AND NOT EXISTS (SELECT 1 FROM working_loans l WHERE l.trade=t.id AND (l.closed IS NULL OR l.closed>=?-8))
        ORDER BY t.id''', (year, year, year)).fetchall()
    for trade, home, owner, sid, savings, level in applicants:
        guild, funds = lender(db, sid)
        amount = min(10, 5 + level + max(0, 9 - savings))
        if funds < amount * (2 if guild else 5):
            continue
        if guild:
            db.execute('UPDATE guilds SET treasury=treasury-? WHERE id=?', (amount, guild))
        else:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (amount, sid))
        db.execute('UPDATE households SET savings=savings+? WHERE id=?', (amount, home))
        fee = 1 if guild else 2
        loan = db.execute('''INSERT INTO working_loans(trade,settlement,guild,issued,due,principal,fee,remaining)
            VALUES(?,?,?,?,?,?,?,?)''', (trade, sid, guild, year, year + 3, amount, fee, amount + fee)).lastrowid
        record(db, year, 'working_loan_issued', owner,
               f'Working loan #{loan}: {amount} coins for household trade #{trade}')


def payee(db, guild, sid, amount):
    """Payee.

    Parameters: db, guild, sid, amount.
    """
    if guild and db.execute('UPDATE guilds SET treasury=treasury+? WHERE id=? AND closed IS NULL', (amount, guild)).rowcount:
        return
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (amount, sid))


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    loans = db.execute('''SELECT
        l.id,
        l.settlement,
        l.guild,
        l.due,
        l.remaining,
        t.household,
        t.proprietor,
        t.closed,
        h.savings,
        h.dissolved
    FROM working_loans l JOIN household_trades t ON t.id=l.trade
        JOIN households h ON h.id=t.household WHERE l.closed IS NULL
          AND (l.due<=? OR t.closed IS NOT NULL OR h.dissolved IS NOT NULL) ORDER BY l.id''', (year,)).fetchall()
    for identity, sid, guild, due, left, household, person, shop_closed, savings, household_closed in loans:
        payment = min(left, max(0, savings - 5)) if household_closed is None else 0
        if payment:
            db.execute('UPDATE households SET savings=savings-? WHERE id=?', (payment, household))
            payee(db, guild, sid, payment)
            db.execute('INSERT INTO working_loan_payments VALUES(?,?,?)', (identity, year, payment))
            left -= payment
        outcome = 'paid' if not left else 'written off' if (
            shop_closed is not None or household_closed is not None or year - due >= 6) else None
        db.execute('UPDATE working_loans SET remaining=?,closed=?,outcome=? WHERE id=?',
                   (left, year if outcome else None, outcome, identity))
        if outcome:
            record(db, year, 'working_loan_closed', person,
                   f'Working loan #{identity}: {outcome}, {left} outstanding')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    settle(db, year)
    issue(db, year)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for identity, trade, guild, year, due, principal, fee, left, outcome in db.execute('''SELECT
        id,
        trade,
        guild,
        issued,
        due,
        principal,
        fee,
        remaining,
        outcome
    FROM working_loans WHERE settlement=? ORDER BY issued DESC,id DESC LIMIT 25''', (sid,)):
        origin = f'guild #{guild}' if guild else 'town fund'
        print(f'Loan #{identity} | trade #{trade} | {origin} | {principal}+{fee} coins | issued {year} due {due}' +
              f' | remaining {left} | {outcome or "open"}')
