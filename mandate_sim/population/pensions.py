"""Elder stipends with household and individual payment records."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE pensions(
    person INTEGER PRIMARY KEY REFERENCES people(id), approved INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('elder','service','hardship')),
    initial_home INTEGER NOT NULL REFERENCES settlements(id), ended INTEGER
);
CREATE TABLE pension_payments(
    person INTEGER NOT NULL REFERENCES pensions(person), year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id), household INTEGER REFERENCES households(id),
    coins INTEGER NOT NULL CHECK(coins>0), PRIMARY KEY(person,year)
);
CREATE INDEX pensions_by_home ON pension_payments(settlement,year);
CREATE TABLE social_budgets(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    enrolled INTEGER NOT NULL, paid INTEGER NOT NULL, suspended INTEGER NOT NULL,
    PRIMARY KEY(settlement,year)
);
CREATE INDEX residents_by_birth ON people(home,birth,id) WHERE death IS NULL;
"""


def enroll(db, year):
    """Enroll.

    Parameters: db, year.
    """
    rules = db.execute('''SELECT
        s.id,
        s.population,
        s.shortage
    FROM settlements s
        WHERE s.population>=35 ORDER BY s.id''').fetchall()
    for home, pop, shortage in rules:
        ceiling = max(1, 2 + pop // 250)
        accepted = db.execute('''SELECT p.id,? - p.birth,
            coalesce((SELECT max(c.merit) FROM guild_certifications c WHERE c.person=p.id),0),
            EXISTS (SELECT 1 FROM council_terms t WHERE t.leader=p.id)
            FROM people p LEFT JOIN household_members m ON m.person=p.id AND m.departed IS NULL
            WHERE p.home=? AND p.death IS NULL AND p.birth<=?-70
                AND NOT EXISTS (SELECT 1 FROM pensions a WHERE a.person=p.id)
                AND (m.household IS NULL OR ?-p.birth>=77)
            ORDER BY (m.household IS NULL) DESC,p.birth,p.loyalty DESC,p.id LIMIT ?''',
                              (year, home, year, year, ceiling)).fetchall()
        for pid, age, merit, served in accepted:
            kind = 'service' if served or merit >= 75 else 'hardship' if shortage or age >= 85 else 'elder'
            db.execute('INSERT INTO pensions VALUES(?,?,?,?,NULL)', (pid, year, kind, home))
            record(db, year, 'pension_approved', pid,
                   f'Approved for {kind} support in settlement #{home}')


def close(db, year):
    """Close.

    Parameters: db, year.
    """
    db.execute('''UPDATE pensions SET ended=? WHERE ended IS NULL AND EXISTS (
        SELECT 1 FROM people p WHERE p.id=pensions.person AND p.death IS NOT NULL
    )''', (year,))


def pay(db, year):
    """Pay.

    Parameters: db, year.
    """
    accounts = {}
    roster = db.execute('''SELECT
        a.person,
        p.home,
        a.kind,
        m.household,
        e.treasury,
        s.population,
        s.shortage
    FROM pensions a JOIN people p ON p.id=a.person JOIN settlements s ON s.id=p.home
        JOIN settlement_economy e ON e.settlement=p.home
        LEFT JOIN household_members m ON m.person=p.id AND m.departed IS NULL
        WHERE a.ended IS NULL AND p.death IS NULL ORDER BY p.home,(a.kind='hardship') DESC,a.approved,p.id''').fetchall()
    for pid, home, kind, household, funds, population, shortage in roster:
        account = accounts.setdefault(
            home, [max(0, min(funds // 7, funds - max(6, population // 30))), 0, 0, 0])
        account[1] += 1
        amount = min(account[0], 3 if kind == 'service' else 2)
        if shortage and kind != 'hardship':
            amount = max(0, amount - 1)
        if not amount:
            account[3] += 1
            continue
        account[0] -= amount
        account[2] += amount
        if household is not None:
            db.execute('UPDATE households SET savings=savings+? WHERE id=?', (amount, household))
        else:
            db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person) DO UPDATE
                SET amount=personal_savings.amount+excluded.amount''', (pid, amount))
        db.execute('INSERT INTO pension_payments VALUES(?,?,?,?,?)',
                   (pid, year, home, household, amount))
    for home, (_, enrolled, total, suspended) in accounts.items():
        db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (total, home))
        db.execute('INSERT INTO social_budgets VALUES(?,?,?,?,?)',
                   (home, year, enrolled, total, suspended))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    close(db, year)
    enroll(db, year)
    pay(db, year)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for year, total, spent, suspended in db.execute('''SELECT
        year,
        enrolled,
        paid,
        suspended
    FROM social_budgets
        WHERE settlement=? ORDER BY year DESC LIMIT 15''', (sid,)):
        print(f'Year {year} | {total:,} eligible | {spent:,} coins paid | {suspended:,} without payment')


def person(db, pid):
    """Person.

    Parameters: db, pid.
    """
    record = db.execute(
        'SELECT approved,kind,ended FROM pensions WHERE person=?', (pid,)).fetchone()
    if record:
        approved, kind, ended = record
        paid = db.execute(
            'SELECT coalesce(sum(coins),0) FROM pension_payments WHERE person=?', (pid,)).fetchone()[0]
        print(f'Stipend | {kind} since {approved} | paid {paid:,} coins' +
              (f' | ended {ended}' if ended is not None else ''))
