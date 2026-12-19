"""Civic bonds with finite local subscribers and auditable repayments."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE civic_bonds(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    sponsor INTEGER NOT NULL REFERENCES people(id), program TEXT NOT NULL,
    issued INTEGER NOT NULL, due INTEGER NOT NULL, principal INTEGER NOT NULL CHECK(principal>0),
    premium INTEGER NOT NULL CHECK(premium>=0), closed INTEGER,
    state TEXT NOT NULL CHECK(state IN ('open','repaid','settled')),
    CHECK((state='open' AND closed IS NULL) OR (state<>'open' AND closed IS NOT NULL))
);
CREATE UNIQUE INDEX current_civic_bond ON civic_bonds(settlement) WHERE closed IS NULL;
CREATE TABLE bond_subscriptions(
    bond INTEGER NOT NULL REFERENCES civic_bonds(id), person INTEGER NOT NULL REFERENCES people(id),
    contribution INTEGER NOT NULL CHECK(contribution>0), claim INTEGER NOT NULL CHECK(claim>=contribution),
    paid INTEGER NOT NULL DEFAULT 0 CHECK(paid BETWEEN 0 AND claim), PRIMARY KEY(bond,person)
);
CREATE INDEX historic_subscription_by_person ON bond_subscriptions(person,bond);
CREATE TABLE bond_redemptions(
    bond INTEGER NOT NULL REFERENCES civic_bonds(id), person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, amount INTEGER NOT NULL CHECK(amount>0), recipient INTEGER REFERENCES people(id),
    PRIMARY KEY(bond,person,year), FOREIGN KEY(bond,person) REFERENCES bond_subscriptions(bond,person)
);
CREATE TABLE civic_credit(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100), updated INTEGER NOT NULL,
    repaid INTEGER NOT NULL DEFAULT 0, settled INTEGER NOT NULL DEFAULT 0
);
"""


def register(db, year):
    """Register.

    Parameters: db, year.
    """
    db.execute('''INSERT OR IGNORE INTO civic_credit(settlement,score,updated)
        SELECT id,55,? FROM settlements''', (year,))


def purpose(db, sid, year, policy, shortage, population):
    """Purpose.

    Parameters: db, sid, year, policy, shortage, population.
    """
    if shortage > population // 16:
        return 'food relief'
    opened = db.execute('''SELECT 1 FROM disasters WHERE settlement=? AND began>=? AND intensity>=47''',
                        (sid, year - 2)).fetchone()
    if opened:
        return 'reconstruction'
    if policy == 'workshops':
        return 'tools and public works'
    return 'general improvements'


def prospects(db, sid, year, amount):
    """Prospects.

    Parameters: db, sid, year, amount.
    """
    offers = []
    available = amount
    for pid, balance in db.execute('''SELECT
        p.id,
        s.amount
    FROM personal_savings s JOIN people p ON p.id=s.person
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=18 AND s.amount>=6
        ORDER BY s.amount DESC,p.id LIMIT 18''', (sid, year)):
        contribution = min(balance // 3, available, 30)
        if contribution:
            offers.append((pid, contribution))
            available -= contribution
        if available <= 0:
            break
    return offers


def issue(db, year):
    """Issue.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        s.id,
        s.population,
        s.shortage,
        c.leader,
        c.policy,
        e.treasury,
        k.score
    FROM settlements s JOIN councils c ON c.settlement=s.id JOIN settlement_economy e ON e.settlement=s.id
        JOIN civic_credit k ON k.settlement=s.id
        WHERE s.population>=100 AND c.leader IS NOT NULL AND k.score>=30
          AND (s.id+?)%5=0 AND e.treasury<=max(35,s.population/12)
          AND NOT EXISTS (SELECT 1 FROM civic_bonds b WHERE b.settlement=s.id AND b.closed IS NULL)
          AND NOT EXISTS (SELECT 1 FROM civic_bonds b WHERE b.settlement=s.id AND b.closed>?)
        ORDER BY s.id''', (year, year - 5)).fetchall()
    for sid, pop, shortage, leader, policy, treasury, score in rows:
        need = max(15, pop // 6 - treasury)
        subscribers = prospects(db, sid, year, need)
        principal = sum(amount for _, amount in subscribers)
        if principal < 10 or len(subscribers) < 2:
            continue
        program = purpose(db, sid, year, policy, shortage, pop)
        premium_rate = 22 if score < 55 else 11
        terms = [(person, amount, amount + max(1, amount * premium_rate // 100))
                 for person, amount in subscribers]
        premium = sum(claim - amount for _, amount, claim in terms)
        identity = db.execute('''INSERT INTO civic_bonds(settlement,sponsor,program,issued,due,principal,premium,state)
            VALUES(?,?,?,?,?,?,?,'open')''', (sid, leader, program, year, year + 5, principal, premium)).lastrowid
        for person, amount, claim in terms:
            db.execute('UPDATE personal_savings SET amount=amount-? WHERE person=?', (amount, person))
            db.execute('INSERT INTO bond_subscriptions(bond,person,contribution,claim) VALUES(?,?,?,?)',
                       (identity, person, amount, claim))
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (principal, sid))
        record(db, year, 'civic_bond_issued', leader,
               f'Settlement #{sid} borrowed {principal} coins through bond #{identity} for {program}')


def payee(db, pid):
    """Payee.

    Parameters: db, pid.
    """
    status = db.execute('SELECT death FROM people WHERE id=?', (pid,)).fetchone()
    if status and status[0] is None:
        return pid
    heir = db.execute('''SELECT id FROM people WHERE death IS NULL AND id IN (
        SELECT id FROM people WHERE mother=? UNION SELECT id FROM people WHERE father=?
    ) ORDER BY birth,id LIMIT 1''', (pid, pid)).fetchone()
    return heir[0] if heir else None


def close(db, year, bond, sid, repaid, remaining):
    """Close.

    Parameters: db, year, bond, sid, repaid, remaining.
    """
    state = 'repaid' if repaid else 'settled'
    db.execute('UPDATE civic_bonds SET closed=?,state=? WHERE id=?', (year, state, bond))
    if repaid:
        db.execute('UPDATE civic_credit SET score=min(100,score+8),repaid=repaid+1,updated=? WHERE settlement=?',
                   (year, sid))
    else:
        db.execute('UPDATE civic_credit SET score=max(0,score-17),settled=settled+1,updated=? WHERE settlement=?',
                   (year, sid))
    record(db, year, f'civic_bond_{state}', None,
           f'Settlement #{sid} closed bond #{bond} with {remaining} coins unpaid')


def redeem(db, year):
    """Redeem.

    Parameters: db, year.
    """
    for bond, sid, issued, treasury, population in db.execute('''SELECT
        b.id,
        b.settlement,
        b.issued,
        e.treasury,
        s.population
    FROM civic_bonds b JOIN settlement_economy e ON e.settlement=b.settlement
        JOIN settlements s ON s.id=b.settlement WHERE b.closed IS NULL AND b.due<=? ORDER BY b.id''',
                                                              (year,)).fetchall():
        claims = db.execute('''SELECT person,claim-paid FROM bond_subscriptions WHERE bond=?
            AND claim>paid ORDER BY claim-paid,person''', (bond,)).fetchall()
        budget = max(0, treasury - max(6, population // 80))
        total = sum(amount for _, amount in claims)
        paid = 0
        for person, owed in claims:
            receiver = payee(db, person)
            amount = min(budget, owed) if receiver else owed
            if not amount:
                continue
            if receiver:
                db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person)
                    DO UPDATE SET amount=personal_savings.amount+excluded.amount''', (receiver, amount))
                budget -= amount
                paid += amount
            else:
                # Unclaimed interest returns to the issuing settlement treasury.
                total -= amount
            db.execute('UPDATE bond_subscriptions SET paid=paid+? WHERE bond=? AND person=?',
                       (amount, bond, person))
            db.execute('INSERT INTO bond_redemptions VALUES(?,?,?,?,?)',
                       (bond, person, year, amount, receiver))
        db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (paid, sid))
        remaining = total - paid
        if remaining <= 0 or year - issued >= 14:
            close(db, year, bond, sid, remaining <= 0, max(0, remaining))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    register(db, year)
    redeem(db, year)
    issue(db, year)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    row = db.execute(
        'SELECT score,repaid,settled FROM civic_credit WHERE settlement=?', (sid,)).fetchone()
    if row is None:
        print('No civic credit record.')
        return
    print(
        f'Settlement #{sid} | credit {row[0]}/100 | repaid {row[1]} | closed with shortfall {row[2]}')
    for bid, program, year, due, principal, premium, state, repayment in db.execute('''SELECT
        b.id,b.program,b.issued,b.due,b.principal,b.premium,b.state,coalesce(sum(s.paid),0)
        FROM civic_bonds b LEFT JOIN bond_subscriptions s ON s.bond=b.id WHERE b.settlement=?
        GROUP BY b.id ORDER BY b.issued DESC,b.id DESC LIMIT 20''', (sid,)):
        print(f'Bond #{bid} | {program} | issued {year} | due {due} | {state} '
              f'| principal {principal} | repaid {repayment}/{principal+premium}')
