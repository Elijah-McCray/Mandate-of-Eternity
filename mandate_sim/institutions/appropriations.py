"""Annual municipal appropriations for staffed civic services."""

SCHEMA = """
CREATE TABLE civic_appropriations(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    service TEXT NOT NULL CHECK(service IN ('Civic Hall','Trade School','Waystation','Granary')),
    allocated INTEGER NOT NULL CHECK(allocated>=0), spent INTEGER NOT NULL DEFAULT 0 CHECK(spent>=0),
    refunded INTEGER NOT NULL DEFAULT 0 CHECK(refunded>=0),
    CHECK(spent+refunded<=allocated), PRIMARY KEY(settlement,year,service)
);
CREATE TABLE appropriation_spending(
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    settlement INTEGER NOT NULL, service TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
    PRIMARY KEY(facility,year),
    FOREIGN KEY(settlement,year,service) REFERENCES civic_appropriations(settlement,year,service)
);
"""


def allocate(db, year):
    """Allocate.

    Parameters: db, year.
    """
    old = db.execute("""SELECT settlement,year,service,allocated-spent-refunded FROM civic_appropriations
        WHERE year<? AND allocated>spent+refunded ORDER BY settlement,year,service""", (year,)).fetchall()
    for town, prior, service, unused in old:
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (unused, town))
        db.execute("""UPDATE civic_appropriations SET refunded=refunded+?
            WHERE settlement=? AND year=? AND service=?""", (unused, town, prior, service))
    towns = db.execute("""SELECT DISTINCT f.settlement,c.policy FROM civic_facilities f
        JOIN councils c ON c.settlement=f.settlement WHERE f.closed IS NULL AND f.opened<?
        AND f.building IN ('Civic Hall','Trade School','Waystation','Granary') ORDER BY f.settlement""", (year,)).fetchall()
    for town, policy in towns:
        funds = db.execute(
            'SELECT treasury FROM settlement_economy WHERE settlement=?', (town,)).fetchone()[0]
        limit = max(0, min(48, (funds - 12) // 4))
        services = db.execute("""SELECT
            building,
            condition
        FROM civic_facilities WHERE settlement=?
            AND closed IS NULL AND opened<? AND building IN ('Civic Hall','Trade School','Waystation','Granary')""",
                              (town, year)).fetchall()
        priority = {'roads': 'Waystation', 'workshops': 'Trade School',
                    'granaries': 'Granary', 'clinics': 'Civic Hall'}
        services.sort(key=lambda item: (item[0] != priority.get(policy), item[0]))
        for service, condition in services:
            if db.execute("""SELECT 1 FROM civic_appropriations WHERE settlement=? AND year=? AND service=?""",
                          (town, year, service)).fetchone():
                continue
            wanted = 4 + condition // 40 + 1 + condition // 50
            amount = min(limit, wanted)
            if amount and db.execute("""UPDATE settlement_economy SET treasury=treasury-?
                WHERE settlement=? AND treasury>=?""", (amount, town, amount + 12)).rowcount:
                db.execute('INSERT INTO civic_appropriations VALUES(?,?,?,?,0,0)',
                           (town, year, service, amount))
                limit -= amount


def spend(db, facility, town, service, year, amount):
    """Spend.

    Parameters: db, facility, town, service, year, amount.
    """
    if amount <= 0:
        raise ValueError('Invalid operating expenditure')
    if db.execute('SELECT 1 FROM appropriation_spending WHERE facility=? AND year=?',
                  (facility, year)).fetchone():
        return False
    changed = db.execute("""UPDATE civic_appropriations SET spent=spent+? WHERE settlement=?
        AND year=? AND service=? AND allocated-spent-refunded>=?""",
                         (amount, town, year, service, amount)).rowcount
    if changed:
        db.execute('INSERT INTO appropriation_spending VALUES(?,?,?,?,?)',
                   (facility, year, town, service, amount))
    return bool(changed)


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for year, service, allocated, spent, refunded in db.execute("""SELECT
        year,
        service,
        allocated,
        spent,
        refunded
    FROM civic_appropriations WHERE settlement=? ORDER BY year DESC,service LIMIT 15 OFFSET ?""",
                                                                (town, (page - 1) * 15)):
        print(f'{year} | {service} | allocated {allocated} | spent {spent} | refunded {refunded}')
