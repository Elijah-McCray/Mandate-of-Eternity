"""Sect endowments, accountable donations, and reciprocal compact loans."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE sect_endowments(
    sect INTEGER PRIMARY KEY REFERENCES organizations(id), balance INTEGER NOT NULL DEFAULT 0 CHECK(balance>=0),
    registered INTEGER NOT NULL
);
CREATE TABLE sect_financial_entries(
    id INTEGER PRIMARY KEY, sect INTEGER NOT NULL REFERENCES sect_endowments(sect),
    year INTEGER NOT NULL, kind TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount<>0),
    person INTEGER REFERENCES people(id), related_sect INTEGER REFERENCES organizations(id)
);
CREATE INDEX sect_revenue_history ON sect_financial_entries(sect,year DESC,id DESC);
CREATE TABLE sect_patronage(
    sect INTEGER NOT NULL REFERENCES sect_endowments(sect), settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, goal TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
    PRIMARY KEY(sect,year)
);
CREATE TABLE compact_loans(
    id INTEGER PRIMARY KEY, compact INTEGER NOT NULL REFERENCES sect_compacts(id),
    lender INTEGER NOT NULL REFERENCES sect_endowments(sect), borrower INTEGER NOT NULL REFERENCES sect_endowments(sect),
    opened INTEGER NOT NULL, due INTEGER NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
    remaining INTEGER NOT NULL CHECK(remaining BETWEEN 0 AND amount), closed INTEGER,
    result TEXT CHECK(result IN ('paid','forgiven')), CHECK(lender<>borrower)
);
CREATE UNIQUE INDEX outstanding_compact_loan ON compact_loans(borrower) WHERE closed IS NULL;
"""


def register(db, year):
    """Register.

    Parameters: db, year.
    """
    db.execute('''INSERT OR IGNORE INTO sect_endowments(sect,registered)
        SELECT id,? FROM organizations WHERE kind='sect' AND dissolved IS NULL''', (year,))


def post(db, sect, year, kind, amount, person=None, other=None):
    """Post.

    Parameters: db, sect, year, kind, amount, person, other.
    """
    if amount == 0:
        return False
    updated = db.execute('UPDATE sect_endowments SET balance=balance+? WHERE sect=? AND balance+?>=0',
                         (amount, sect, amount)).rowcount
    if not updated:
        return False
    db.execute('''INSERT INTO sect_financial_entries(sect,year,kind,amount,person,related_sect)
        VALUES(?,?,?,?,?,?)''', (sect, year, kind, amount, person, other))
    return True


def donations(db, year):
    """Donations.

    Parameters: db, year.
    """
    donors = db.execute('''SELECT
        m.organization,
        m.person,
        w.amount,
        p.loyalty
    FROM memberships m
        JOIN people p ON p.id=m.person JOIN personal_savings w ON w.person=m.person
        JOIN organizations o ON o.id=m.organization JOIN sect_responsibilities r
            ON r.organization=m.organization AND r.person=m.person
        WHERE m.kind='sect' AND p.death IS NULL AND o.dissolved IS NULL AND p.home=o.home
            AND w.amount>=15 AND p.loyalty>=68 AND r.merit>=5 AND (p.id+?)%4=0
        ORDER BY m.organization,m.person''', (year,)).fetchall()
    for sect, pid, cash, loyalty in donors:
        amount = min(6, cash // 10 + loyalty // 50)
        db.execute('UPDATE personal_savings SET amount=amount-? WHERE person=?', (amount, pid))
        if not post(db, sect, year, 'member donation', amount, pid):
            raise ValueError(f'Cannot register donation to sect #{sect}.')


def patronage(db, year):
    """Patronage.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT
        o.id,
        o.home,
        c.doctrine,
        p.leader,
        e.balance,
        t.treasury
    FROM organizations o JOIN sect_charters c ON c.organization=o.id
        JOIN sect_endowments e ON e.sect=o.id JOIN councils p ON p.settlement=o.home
        JOIN settlement_economy t ON t.settlement=o.home JOIN settlements s ON s.id=o.home
        WHERE o.kind='sect' AND o.dissolved IS NULL AND p.leader IS NOT NULL AND s.shortage=0
          AND e.balance<=25 AND (o.id+?)%5=0
          AND ((c.doctrine='archives' AND p.policy='workshops') OR
               (c.doctrine='outreach' AND p.policy IN ('clinics','granaries')) OR
               (c.doctrine='expeditions' AND p.policy='roads'))
        ORDER BY o.id''', (year,)).fetchall()
    for sect, home, doctrine, sponsor, balance, cash in candidates:
        amount = min(15, max(0, cash // 12))
        if amount < 4:
            continue
        paid = db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                          (amount, home, amount)).rowcount
        if not paid:
            continue
        if not post(db, sect, year, 'town grant', amount, sponsor):
            raise ValueError(f'Cannot fund sect #{sect}.')
        db.execute('INSERT INTO sect_patronage VALUES(?,?,?,?,?)',
                   (sect, home, year, doctrine, amount))
        record(db, year, 'sect_patronage', sponsor,
               f'Settlement #{home} granted {amount} coins to sect #{sect}')


def issue(db, year):
    """Issue.

    Parameters: db, year.
    """
    available = db.execute('''SELECT
        c.id,
        c.first,
        c.second,
        a.balance,
        b.balance
    FROM sect_compacts c
        JOIN sect_endowments a ON a.sect=c.first JOIN sect_endowments b ON b.sect=c.second
        WHERE c.ended IS NULL AND c.expires>=? AND (c.id+?)%4=0 ORDER BY c.id''', (year + 4, year)).fetchall()
    for identity, first, second, _, _ in available:
        balances = dict(db.execute(
            'SELECT sect,balance FROM sect_endowments WHERE sect IN (?,?)', (first, second)))
        lender, borrower = sorted((first, second), key=lambda oid: (-balances[oid], oid))
        if balances[lender] < 38 or balances[borrower] > 7:
            continue
        if db.execute('''SELECT 1 FROM compact_loans WHERE borrower=? AND (closed IS NULL OR closed>=?-6)''',
                      (borrower, year)).fetchone():
            continue
        amount = min(14, balances[lender] // 4)
        if not post(db, lender, year, 'compact loan', -amount, other=borrower):
            continue
        if not post(db, borrower, year, 'compact loan receipt', amount, other=lender):
            raise ValueError(f'Loan recipient sect #{borrower} has no endowment.')
        kid = db.execute('''INSERT INTO compact_loans(compact,lender,borrower,opened,due,amount,remaining)
            VALUES(?,?,?,?,?,?,?)''', (identity, lender, borrower, year, year + 4, amount, amount)).lastrowid
        record(db, year, 'sect_loan', None,
               f'Compact loan #{kid}: sect #{lender} lent {amount} coins to sect #{borrower}')


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        a.id,
        a.lender,
        a.borrower,
        a.remaining,
        e.balance,
        o.dissolved,
        p.dissolved,
        a.due
    FROM compact_loans a JOIN sect_endowments e ON e.sect=a.borrower
        JOIN organizations o ON o.id=a.borrower JOIN organizations p ON p.id=a.lender
        WHERE a.closed IS NULL AND (a.due<=? OR o.dissolved IS NOT NULL OR p.dissolved IS NOT NULL)
        ORDER BY a.id''', (year,)).fetchall()
    for identity, lender, borrower, remaining, _, closed_a, closed_b, due in rows:
        cash = db.execute('SELECT balance FROM sect_endowments WHERE sect=?',
                          (borrower,)).fetchone()[0]
        pay = 0 if closed_b is not None else min(
            remaining, max(0, cash - (0 if closed_a is not None else 5)))
        if pay:
            if not post(db, borrower, year, 'compact repayment', -pay, other=lender):
                continue
            post(db, lender, year, 'compact repayment receipt', pay, other=borrower)
            remaining -= pay
        outcome = 'paid' if not remaining else 'forgiven' if (
            closed_a is not None or closed_b is not None or year - due >= 8) else None
        db.execute('UPDATE compact_loans SET remaining=?,closed=?,result=? WHERE id=?',
                   (remaining, year if outcome else None, outcome, identity))
        if outcome:
            record(db, year, 'sect_loan_' + outcome, None,
                   f'Compact loan #{identity} {outcome} with {remaining} coins outstanding')


def close_endowments(db, year):
    """Close endowments.

    Parameters: db, year.
    """
    for sect, home, balance in db.execute('''SELECT
        e.sect,
        o.home,
        e.balance
    FROM sect_endowments e
        JOIN organizations o ON o.id=e.sect WHERE e.balance>0 AND o.dissolved IS NOT NULL
        ORDER BY e.sect''').fetchall():
        if post(db, sect, year, 'endowment transferred', -balance):
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (balance, home))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    register(db, year)
    donations(db, year)
    patronage(db, year)
    settle(db, year)
    close_endowments(db, year)
    issue(db, year)


def inspect(db, sect):
    """Inspect.

    Parameters: db, sect.
    """
    row = db.execute('SELECT balance,registered FROM sect_endowments WHERE sect=?',
                     (sect,)).fetchone()
    if not row:
        print('No separate endowment is registered.')
        return
    print(f'Sect #{sect} | balance {row[0]} | opened {row[1]}')
    for year, kind, amount, person, other in db.execute('''SELECT
        year,
        kind,
        amount,
        person,
        related_sect
    FROM sect_financial_entries WHERE sect=? ORDER BY year DESC,id DESC LIMIT 30''', (sect,)):
        print(f'  Year {year} | {kind} | {amount:+} coins' +
              (f' | person #{person}' if person else '') + (f' | sect #{other}' if other else ''))
