"""Funded municipal hardship advances and household repayments."""

from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get

SCHEMA = """
CREATE TABLE household_advances(
    id INTEGER PRIMARY KEY, household INTEGER NOT NULL REFERENCES households(id),
    creditor INTEGER NOT NULL REFERENCES settlements(id), issued INTEGER NOT NULL,
    principal INTEGER NOT NULL CHECK(principal>0), balance INTEGER NOT NULL CHECK(balance>=0 AND balance<=principal),
    closed INTEGER, outcome TEXT CHECK(outcome IN ('repaid','written off')),
    CHECK((closed IS NULL)=(outcome IS NULL)), UNIQUE(household,issued)
);
CREATE INDEX open_household_credit ON household_advances(household,creditor) WHERE closed IS NULL;
CREATE TABLE household_credit_payments(
    advance INTEGER NOT NULL REFERENCES household_advances(id), year INTEGER NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>0), PRIMARY KEY(advance,year)
);
"""


def advance(db, year):
    """Advance.

    Parameters: db, year.
    """
    if not get(db, 'municipal-credit'):
        return
    rows = db.execute('''SELECT h.id,h.home,h.savings,a.wages,a.dependents,
        coalesce((SELECT sum(balance) FROM household_advances l WHERE l.household=h.id AND l.closed IS NULL),0),
        (SELECT count(*) FROM household_goods_use u WHERE u.household=h.id AND u.year=?
            AND u.product IN ('cloth','ceramics'))
        FROM household_accounts a JOIN households h ON h.id=a.household WHERE h.dissolved IS NULL
        AND h.savings+a.wages-a.dependents*2-a.wages/8<0 ORDER BY h.home,h.id''', (year,)).fetchall()
    for household, town, savings, wages, dependents, debt, domestic in rows:
        need = max(0, dependents * 2 + wages // 8 - savings - wages - domestic)
        amount = min(need, max(0, 18 - debt), 12)
        if not amount:
            continue
        if not db.execute('''UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?''',
                          (amount, town, amount + 20)).rowcount:
            continue
        db.execute('UPDATE households SET savings=savings+? WHERE id=?', (amount, household))
        identity = db.execute('''INSERT INTO household_advances(household,creditor,issued,principal,balance)
            VALUES(?,?,?,?,?)''', (household, town, year, amount, amount)).lastrowid
        record(db, year, 'household_advance', None,
               f'Household #{household} received advance #{identity} of {amount} coins')


def collect(db, year):
    """Collect.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        a.id,
        a.household,
        a.creditor,
        a.balance,
        h.home,
        h.savings,
        h.dissolved
    FROM household_advances a JOIN households h ON h.id=a.household WHERE a.closed IS NULL
        ORDER BY a.issued,a.id''').fetchall()
    for identity, household, creditor, balance, home, savings, dissolved in rows:
        if dissolved is not None:
            db.execute(
                "UPDATE household_advances SET closed=?,outcome='written off' WHERE id=?", (year, identity))
            continue
        if home != creditor:
            continue
        # Read the live balance after earlier repayments for the same household.
        available = db.execute(
            'SELECT max(0,savings-8) FROM households WHERE id=?', (household,)).fetchone()[0]
        amount = min(balance, available, 4)
        if not amount:
            continue
        db.execute('UPDATE households SET savings=savings-? WHERE id=?', (amount, household))
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                   (amount, creditor))
        db.execute('INSERT INTO household_credit_payments VALUES(?,?,?)', (identity, year, amount))
        db.execute('''UPDATE household_advances SET balance=balance-?,closed=?,outcome=? WHERE id=?''',
                   (amount, year if amount == balance else None, 'repaid' if amount == balance else None, identity))


def inspect(db, household, page=1):
    """Inspect.

    Parameters: db, household, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, creditor, year, principal, balance, outcome in db.execute('''SELECT
        id,
        creditor,
        issued,
        principal,
        balance,
        outcome
    FROM household_advances WHERE household=? ORDER BY issued DESC,id DESC LIMIT 15 OFFSET ?''',
                                                                            (household, (page - 1) * 15)):
        print(
            f'Advance #{identity} | town #{creditor} | {year} | {balance}/{principal} owed | {outcome or "open"}')
