"""Individual wills, estates, and named custodians for inherited heirlooms."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE wills(
    id INTEGER PRIMARY KEY, testator INTEGER NOT NULL REFERENCES people(id),
    written INTEGER NOT NULL, executor INTEGER REFERENCES people(id), superseded INTEGER,
    settled INTEGER, UNIQUE(testator,written)
);
CREATE UNIQUE INDEX current_will ON wills(testator) WHERE superseded IS NULL;
CREATE TABLE will_allocations(
    will INTEGER NOT NULL REFERENCES wills(id), beneficiary INTEGER NOT NULL REFERENCES people(id),
    weight INTEGER NOT NULL CHECK(weight>0), priority INTEGER NOT NULL,
    PRIMARY KEY(will,beneficiary)
);
CREATE TABLE personal_estates(
    person INTEGER PRIMARY KEY REFERENCES people(id), will INTEGER REFERENCES wills(id),
    death_year INTEGER NOT NULL, settled INTEGER NOT NULL, settlement INTEGER REFERENCES settlements(id),
    balance INTEGER NOT NULL CHECK(balance>=0), town_share INTEGER NOT NULL CHECK(town_share BETWEEN 0 AND balance)
);
CREATE TABLE personal_distributions(
    estate INTEGER NOT NULL REFERENCES personal_estates(person), heir INTEGER NOT NULL REFERENCES people(id),
    amount INTEGER NOT NULL CHECK(amount>0), entitlement TEXT NOT NULL, PRIMARY KEY(estate,heir)
);
CREATE INDEX estate_receipts_by_heir ON personal_distributions(heir,estate);
"""


@dataclass(frozen=True)
class Beneficiary:
    """Beneficiary data and behavior."""
    person: int
    weight: int
    entitlement: str


def children(db, person):
    """Children.

    Parameters: db, person.
    """
    return db.execute('''SELECT
        id,
        birth
    FROM people WHERE death IS NULL AND id IN (
        SELECT id FROM people WHERE mother=? UNION SELECT id FROM people WHERE father=?
    ) ORDER BY birth,id''', (person, person)).fetchall()


def spouse(db, person, year=None):
    """Spouse.

    Parameters: db, person, year.
    """
    row = db.execute('''SELECT p.id FROM household_members m JOIN households h ON h.id=m.household
        JOIN people p ON p.id=CASE WHEN h.founder=m.person THEN h.partner ELSE h.founder END
        WHERE m.person=? AND m.role='partner' AND (m.departed IS NULL OR m.departed=?)
          AND (h.dissolved IS NULL OR h.dissolved=?) AND p.death IS NULL
        ORDER BY m.joined DESC,h.id DESC LIMIT 1''', (person, year, year)).fetchone()
    return row[0] if row else None


def default_heirs(db, person, year=None):
    """Default heirs.

    Parameters: db, person, year.
    """
    beneficiaries = {pid: Beneficiary(pid, 2, 'child') for pid, _ in children(db, person)}
    partner = spouse(db, person, year)
    if partner is not None and partner not in beneficiaries:
        beneficiaries[partner] = Beneficiary(partner, 3, 'partner')
    if beneficiaries:
        return list(beneficiaries.values())
    siblings = db.execute('''SELECT q.id FROM people p JOIN people q
        ON ((p.mother IS NOT NULL AND p.mother=q.mother) OR (p.father IS NOT NULL AND p.father=q.father))
        WHERE p.id=? AND q.id<>p.id AND q.death IS NULL ORDER BY q.birth,q.id LIMIT 6''', (person,)).fetchall()
    return [Beneficiary(pid, 1, 'sibling') for (pid,) in siblings]


def formal_heirs(db, will):
    """Formal heirs.

    Parameters: db, will.
    """
    return [Beneficiary(person, weight, 'will') for person, weight in db.execute('''SELECT
        a.beneficiary,
        a.weight
    FROM will_allocations a JOIN people p ON p.id=a.beneficiary
        WHERE a.will=? AND p.death IS NULL ORDER BY a.priority,a.beneficiary''', (will,))]


def prepare(db, year):
    """Prepare.

    Parameters: db, year.
    """
    eligible = db.execute('''SELECT
        w.person,
        w.amount,
        p.home,
        p.loyalty
    FROM personal_savings w
        JOIN people p ON p.id=w.person WHERE w.amount>=8 AND p.death IS NULL
          AND p.birth<=?-50 AND (w.person*431+?)%5=0
          AND NOT EXISTS (SELECT 1 FROM wills t WHERE t.testator=p.id AND t.superseded IS NULL
              AND (t.written>=?-9 OR EXISTS (SELECT 1 FROM will_allocations a
                  JOIN people q ON q.id=a.beneficiary WHERE a.will=t.id AND q.death IS NULL)))
        ORDER BY w.person''', (year, year, year)).fetchall()
    for person, balance, home, loyalty in eligible:
        heirs = default_heirs(db, person)
        if not heirs:
            continue
        if loyalty >= 76:
            heirs.sort(key=lambda item: (item.entitlement != 'partner', item.person))
        db.execute('UPDATE wills SET superseded=? WHERE testator=? AND superseded IS NULL', (year, person))
        identity = db.execute('INSERT INTO wills(testator,written,executor) VALUES(?,?,?)',
                              (person, year, heirs[0].person)).lastrowid
        db.executemany('INSERT INTO will_allocations VALUES(?,?,?,?)',
                       ((identity, entry.person, entry.weight, index) for index, entry in enumerate(heirs, 1)))
        record(db, year, 'will_registered', person,
               f'Registered will #{identity} with {len(heirs)} beneficiaries')


def split(balance, beneficiaries):
    """Split.

    Parameters: balance, beneficiaries.
    """
    if not beneficiaries:
        return []
    total = sum(item.weight for item in beneficiaries)
    base = [balance * item.weight // total for item in beneficiaries]
    residue = balance - sum(base)
    # Allocate odd coins by fractional entitlement, then by registered order.
    ordered = sorted(range(len(base)),
                     key=lambda i: (-(balance * beneficiaries[i].weight % total), i))
    for index in ordered[:residue]:
        base[index] += 1
    return [(item, share) for item, share in zip(beneficiaries, base) if share]


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    people = db.execute('''SELECT
        p.id,
        p.home,
        p.death,
        b.amount,
        w.id
    FROM people p
        JOIN personal_savings b ON b.person=p.id LEFT JOIN wills w ON w.testator=p.id AND w.superseded IS NULL
        WHERE p.death=? AND b.amount>0 ORDER BY p.id''', (year,)).fetchall()
    for person, home, death, balance, will in people:
        heirs = formal_heirs(db, will) if will else []
        portions = split(balance, heirs or default_heirs(db, person, year))
        communal = 0 if portions else balance
        # Archived worlds can have a resident without a town. In that case
        # retain unclaimed cash in the estate itself until it can be assigned.
        db.execute('INSERT INTO personal_estates VALUES(?,?,?,?,?,?,?)',
                   (person, will, death, year, home, balance, communal if home is not None else 0))
        if will:
            db.execute('UPDATE wills SET settled=? WHERE id=?', (year, will))
        db.execute('UPDATE personal_savings SET amount=0 WHERE person=?', (person,))
        for heir, amount in portions:
            db.execute('INSERT INTO personal_distributions VALUES(?,?,?,?)',
                       (person, heir.person, amount, heir.entitlement))
            db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person) DO UPDATE
                SET amount=personal_savings.amount+excluded.amount''', (heir.person, amount))
            if amount >= 4:
                record(db, year, 'estate_inherited', heir.person,
                       f'Received {amount} coins from estate of person #{person}')
        if communal and home is not None:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (communal, home))
            record(db, year, 'estate_escheated', person,
                   f'{communal} unclaimed coins transferred to settlement #{home}')


def custodian(db, person, affinity, year):
    """Custodian.

    Parameters: db, person, affinity, year.
    """
    will = db.execute(
        'SELECT id FROM wills WHERE testator=? AND superseded IS NULL', (person,)).fetchone()
    options = formal_heirs(db, will[0]) if will else []
    options = options or default_heirs(db, person, year)
    eligible = []
    for index, entry in enumerate(options):
        row = db.execute('SELECT home,root,physique FROM people WHERE id=?',
                         (entry.person,)).fetchone()
        if row[0] is not None:
            suitable = affinity == 0 or row[1] == affinity or bool(row[2])
            eligible.append((bool(suitable), -index, entry.person, row[0]))
    if not eligible:
        return None
    _, _, heir, home = max(eligible)
    return heir, home


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    settle(db, year)
    prepare(db, year)


def inspect(db, person):
    """Inspect.

    Parameters: db, person.
    """
    for will, year, executor, ended in db.execute('''SELECT
        id,
        written,
        executor,
        superseded
    FROM wills
        WHERE testator=? ORDER BY written DESC LIMIT 10''', (person,)):
        print(f'Will #{will} | written {year} | executor #{executor}' +
              (f' | replaced {ended}' if ended is not None else ''))
        for heir, share in db.execute('SELECT beneficiary,weight FROM will_allocations WHERE will=? ORDER BY priority', (will,)):
            print(f'  person #{heir} | allocation weight {share}')
    estate = db.execute(
        'SELECT balance,town_share,settled FROM personal_estates WHERE person=?', (person,)).fetchone()
    if estate:
        print(f'Estate settled {estate[2]} | {estate[0]} coins | {estate[1]} to town')
    for source, heir, amount, kind in db.execute('''SELECT
        estate,
        heir,
        amount,
        entitlement
    FROM personal_distributions
        WHERE estate=? OR heir=? ORDER BY estate DESC,heir LIMIT 20''', (person, person)):
        print(f'Estate of #{source} | #{heir} received {amount} coins as {kind}')
