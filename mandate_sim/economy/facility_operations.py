"""Annual funded operation of civic halls and trade-school facilities."""

from mandate_sim.institutions import appropriations
from mandate_sim.economy import facility_history

SCHEMA = """
CREATE TABLE facility_operations(
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    caretaker INTEGER REFERENCES people(id), wages INTEGER NOT NULL CHECK(wages>=0),
    supplies INTEGER NOT NULL CHECK(supplies>=0), slots INTEGER NOT NULL CHECK(slots>=0),
    reason TEXT NOT NULL, PRIMARY KEY(facility,year),
    CHECK((slots=0) OR (caretaker IS NOT NULL AND wages>0))
);
CREATE INDEX facility_caretaker_year ON facility_operations(caretaker,year);
"""


def operate(db, year):
    """Operate.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity

    facilities = db.execute("""SELECT
        id,
        settlement,
        building,
        condition
    FROM civic_facilities
        WHERE closed IS NULL AND opened<? AND building IN ('Civic Hall','Trade School','Waystation','Granary') ORDER BY id""",
                            (year,)).fetchall()
    for facility, town, building, condition in facilities:
        if db.execute('SELECT 1 FROM facility_operations WHERE facility=? AND year=?',
                      (facility, year)).fetchone():
            continue
        candidates = db.execute("""SELECT
            p.id,
            m.household
        FROM people p JOIN professions f ON f.person=p.id
            LEFT JOIN household_members m ON m.person=p.id AND m.departed IS NULL
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 20 AND 70
              AND (f.profession IN ('scribe','artisan') OR (?='Granary' AND f.profession='merchant'))
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS(SELECT 1 FROM facility_operations o WHERE o.caretaker=p.id AND o.year=?)
              AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id AND w.status='active')
            ORDER BY f.qualified DESC,CASE f.profession WHEN 'scribe' THEN 0 ELSE 1 END,
                p.comprehension DESC,p.id LIMIT 8""", (town, year, building, year)).fetchall()
        available = labor_capacity.service_slots(db, year, (row[0] for row in candidates),
                                                 'civic facility operations', 2)
        selected = available[0] if available else None
        staff = next((row for row in candidates if row[0] == selected), None)
        if condition < 20 or staff is None:
            reason = 'unsafe building' if condition < 20 else 'no available caretaker'
            db.execute('INSERT INTO facility_operations VALUES(?,?,NULL,0,0,0,?)',
                       (facility, year, reason))
            facility_history.service(db, facility, year, reason)
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dependency_versions'").fetchone():
                from mandate_sim.runtime import dependencies, scheduler
                dependencies.publish(db, 'facility', facility, scheduler.year_tick(year), reason)
            continue
        wages = 3 + condition // 40
        supplies = 1 + condition // 50
        funded = appropriations.spend(db, facility, town, building, year, wages + supplies)
        if not funded:
            db.execute('INSERT INTO facility_operations VALUES(?,?,NULL,0,0,0,?)',
                       (facility, year, 'operating funds unavailable'))
            facility_history.service(db, facility, year, 'operating funds unavailable')
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dependency_versions'").fetchone():
                from mandate_sim.runtime import dependencies, scheduler
                dependencies.publish(db, 'facility', facility, scheduler.year_tick(
                    year), 'operating funds unavailable')
            continue
        person, household = staff
        if household is None:
            db.execute("""INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person)
                DO UPDATE SET amount=personal_savings.amount+excluded.amount""", (person, wages))
        else:
            db.execute('UPDATE households SET savings=savings+? WHERE id=?', (wages, household))
        slots = (max(1, condition // 10) if building == 'Granary' else
                 max(1, condition // 20) if building == 'Civic Hall' else
                 max(1, condition // 15) if building == 'Waystation' else max(2, condition // 8))
        db.execute('INSERT INTO facility_operations VALUES(?,?,?,?,?,?,?)',
                   (facility, year, person, wages, supplies, slots, 'operating'))
        labor_capacity.record_service(db, year, person, 'civic facility operations',
                                      'facility operation', facility, paid=True)


def slots(db, facility, year):
    """Slots.

    Parameters: db, facility, year.
    """
    row = db.execute('SELECT slots FROM facility_operations WHERE facility=? AND year=?',
                     (facility, year)).fetchone()
    return row[0] if row else 0


def school_facility(db, town):
    """School facility.

    Parameters: db, town.
    """
    row = db.execute("""SELECT id FROM civic_facilities WHERE settlement=?
        AND building='Trade School' AND closed IS NULL ORDER BY condition DESC,id LIMIT 1""",
                     (town,)).fetchone()
    return row[0] if row else None


def school_slots(db, town, year):
    """School slots.

    Parameters: db, town, year.
    """
    facility = school_facility(db, town)
    return slots(db, facility, year) if facility is not None else None


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for facility, building, year, caretaker, wages, supplies, places, reason in db.execute("""SELECT
        f.id,
        f.building,
        o.year,
        o.caretaker,
        o.wages,
        o.supplies,
        o.slots,
        o.reason
    FROM facility_operations o JOIN civic_facilities f ON f.id=o.facility
        WHERE f.settlement=? ORDER BY o.year DESC,f.id LIMIT 15 OFFSET ?""", (town, (page - 1) * 15)):
        print(f'{year} | {building} #{facility} | {places} slots | caretaker {caretaker}'
              f' | wages {wages}, supplies {supplies} | {reason}')
