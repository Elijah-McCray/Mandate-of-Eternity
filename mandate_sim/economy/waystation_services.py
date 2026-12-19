"""Paid, capacity-limited lodging for actual study journeys."""

from mandate_sim.economy import facility_access

SCHEMA = """
CREATE TABLE waystation_stays(
    journey INTEGER NOT NULL REFERENCES study_journeys(id), leg TEXT NOT NULL CHECK(leg IN ('outbound','return')),
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    fee INTEGER NOT NULL CHECK(fee>0), comfort INTEGER NOT NULL CHECK(comfort BETWEEN 0 AND 100),
    PRIMARY KEY(journey,leg)
);
CREATE INDEX waystation_occupancy ON waystation_stays(facility,year);
"""


def stay(db, journey, leg, town, year, purse):
    """Stay.

    Parameters: db, journey, leg, town, year, purse.
    """
    if leg not in ('outbound', 'return') or purse < 0:
        raise ValueError('Invalid stay request')
    prior = db.execute('SELECT fee FROM waystation_stays WHERE journey=? AND leg=?',
                       (journey, leg)).fetchone()
    if prior:
        return 0
    row = db.execute("""SELECT
        f.id,
        f.condition,
        o.slots
    FROM civic_facilities f
        LEFT JOIN facility_operations o ON o.facility=f.id AND o.year=?
        WHERE f.settlement=? AND f.building='Waystation' AND f.closed IS NULL
        ORDER BY f.condition DESC,f.id LIMIT 1""",
                     (year, town)).fetchone()
    if not row:
        return 0
    facility, condition, slots = row
    traveler = db.execute('SELECT person FROM study_journeys WHERE id=?', (journey,)).fetchone()
    if not traveler or not facility_access.decide(db, facility, 'lodging', year,
                                                  journey * 2 + int(leg == 'return'), traveler[0]):
        return 0
    occupied = db.execute('SELECT count(*) FROM waystation_stays WHERE facility=? AND year=?',
                          (facility, year)).fetchone()[0]
    fee = 1 + condition // 50
    if not slots or occupied >= slots or purse < fee:
        return 0
    if not db.execute("""UPDATE study_journeys SET stipend=stipend-?
        WHERE id=? AND ended IS NULL AND stipend>=?""", (fee, journey, fee)).rowcount:
        return 0
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (fee, town))
    db.execute('INSERT INTO waystation_stays VALUES(?,?,?,?,?,?)',
               (journey, leg, facility, year, fee, condition))
    return fee


def rest_bonus(db, journey):
    """Rest bonus.

    Parameters: db, journey.
    """
    row = db.execute("SELECT comfort FROM waystation_stays WHERE journey=? AND leg='outbound'",
                     (journey,)).fetchone()
    return row[0] // 20 if row else 0


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for journey, leg, facility, year, fee, comfort in db.execute("""SELECT
        s.journey,
        s.leg,
        s.facility,
        s.year,
        s.fee,
        s.comfort
    FROM waystation_stays s JOIN civic_facilities f ON f.id=s.facility
        WHERE f.settlement=? ORDER BY s.year DESC,s.journey DESC LIMIT 15 OFFSET ?""",
                                                                 (town, (page - 1) * 15)):
        print(
            f'Journey #{journey} | {leg} | waystation #{facility} | {year} | fee {fee} | comfort {comfort}')
