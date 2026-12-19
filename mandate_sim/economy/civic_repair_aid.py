"""Neighboring towns share civic repair fittings over safe roads."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE civic_repair_aid(
    facility INTEGER NOT NULL, year INTEGER NOT NULL,
    donor INTEGER NOT NULL REFERENCES settlements(id),
    recipient INTEGER NOT NULL REFERENCES settlements(id),
    fittings INTEGER NOT NULL CHECK(fittings>0),
    PRIMARY KEY(facility,year), UNIQUE(donor,year),
    FOREIGN KEY(facility,year) REFERENCES civic_maintenance(facility,year),
    CHECK(donor<>recipient)
);
CREATE INDEX civic_aid_by_recipient ON civic_repair_aid(recipient,year DESC);
"""


def choose(db, year, town, quantity):
    """Choose.

    Parameters: db, year, town, quantity.
    """
    return db.execute('''WITH neighbors AS (
        SELECT CASE WHEN r.first=? THEN r.second ELSE r.first END donor,r.condition
        FROM roads r JOIN regional_relations p ON p.first=r.first AND p.second=r.second
        WHERE (r.first=? OR r.second=?) AND r.opened<=? AND r.blocked_until<?
            AND r.condition>=40 AND p.pact_since IS NOT NULL AND p.trust>=55
    )
    SELECT s.id FROM neighbors n JOIN settlements s ON s.id=n.donor
        JOIN civic_repair_reserves a ON a.settlement=s.id
    WHERE s.shortage=0 AND a.fittings>=?+6
      AND NOT EXISTS (SELECT 1 FROM disasters d WHERE d.settlement=s.id AND d.resolved IS NULL)
      AND NOT EXISTS (SELECT 1 FROM civic_repair_aid q WHERE q.donor=s.id AND q.year=?)
      AND NOT EXISTS (SELECT 1 FROM civic_facilities f WHERE f.settlement=s.id
          AND f.closed IS NULL AND f.condition<40)
    ORDER BY a.fittings DESC,n.condition DESC,s.id LIMIT 1''',
                      (town, town, town, year, year, quantity, year)).fetchone()


def send(db, year, facility, donor, town, quantity):
    """Send.

    Parameters: db, year, facility, donor, town, quantity.
    """
    changed = db.execute('''UPDATE civic_repair_reserves SET fittings=fittings-?
        WHERE settlement=? AND fittings>=?''', (quantity, donor, quantity + 6)).rowcount
    if not changed:
        raise RuntimeError(f'Civic repair aid from settlement #{donor} was no longer available')
    db.execute('INSERT INTO civic_repair_aid VALUES(?,?,?,?,?)',
               (facility, year, donor, town, quantity))
    record(db, year, 'civic_repair_aid_received', None,
           f'Settlement #{donor} sent {quantity} fittings to settlement #{town} for facility #{facility}')


def inspect(db, town):
    """Inspect.

    Parameters: db, town.
    """
    for year, facility, donor, recipient, quantity in db.execute('''SELECT
        year,
        facility,
        donor,
        recipient,
        fittings
    FROM civic_repair_aid
        WHERE donor=? OR recipient=? ORDER BY year DESC,facility LIMIT 12''', (town, town)):
        print(
            f'  Year {year} | settlement #{donor} sent #{recipient} {quantity} fittings for facility #{facility}')
