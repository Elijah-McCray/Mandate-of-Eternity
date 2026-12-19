"""Funded annual operation and service capacity for public dispensaries."""

from mandate_sim.economy import facility_access, labor_capacity
from mandate_sim.economy import facility_history


SCHEMA = """
CREATE TABLE clinic_operations(
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    healer INTEGER REFERENCES people(id), wages INTEGER NOT NULL CHECK(wages>=0),
    supplies INTEGER NOT NULL CHECK(supplies>=0), slots INTEGER NOT NULL CHECK(slots>=0),
    reason TEXT NOT NULL, PRIMARY KEY(facility,year),
    CHECK(slots=0 OR (healer IS NOT NULL AND wages>0))
);
CREATE INDEX clinic_operator_year ON clinic_operations(healer,year);
CREATE TABLE clinic_service_uses(
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    service TEXT NOT NULL CHECK(service IN ('medicine preparation','treatment','follow-up')),
    subject INTEGER NOT NULL, person INTEGER REFERENCES people(id),
    provider INTEGER NOT NULL REFERENCES people(id),
    PRIMARY KEY(facility,year,service,subject)
);
CREATE INDEX clinic_service_capacity ON clinic_service_uses(facility,year);
"""


def operate(db, year):
    """Operate.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        f.id,
        f.settlement,
        f.condition
    FROM civic_facilities f
        WHERE f.building='Dispensary' AND f.closed IS NULL AND f.opened<? ORDER BY f.id''',
                      (year,)).fetchall()
    for facility, town, condition in rows:
        if db.execute('SELECT 1 FROM clinic_operations WHERE facility=? AND year=?',
                      (facility, year)).fetchone():
            continue
        candidates = db.execute('''SELECT
            p.id,
            m.household
        FROM people p
            JOIN professions f ON f.person=p.id
            LEFT JOIN household_members m ON m.person=p.id AND m.departed IS NULL
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 22 AND 70
              AND f.profession='healer'
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 8''', (town, year)).fetchall()
        available = labor_capacity.service_slots(db, year, (row[0] for row in candidates),
                                                 'civic facility operations', 2)
        selected = available[0] if available else None
        staff = next((row for row in candidates if row[0] == selected), None)
        if condition < 20 or staff is None:
            reason = 'unsafe dispensary' if condition < 20 else 'no available healer'
            db.execute('INSERT INTO clinic_operations VALUES(?,?,NULL,0,0,0,?)',
                       (facility, year, reason))
            facility_history.service(db, facility, year, reason)
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dependency_versions'").fetchone():
                from mandate_sim.runtime import dependencies, scheduler
                dependencies.publish(db, 'facility', facility, scheduler.year_tick(year), reason)
            continue
        wages = 4 + condition // 40
        supplies = 2 + condition // 45
        cost = wages + supplies
        if not db.execute('''UPDATE settlement_economy SET treasury=treasury-?
            WHERE settlement=? AND treasury>=?''', (cost, town, cost + 12)).rowcount:
            db.execute('INSERT INTO clinic_operations VALUES(?,?,NULL,0,0,0,?)',
                       (facility, year, 'clinic funds unavailable'))
            facility_history.service(db, facility, year, 'clinic funds unavailable')
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dependency_versions'").fetchone():
                from mandate_sim.runtime import dependencies, scheduler
                dependencies.publish(db, 'facility', facility,
                                     scheduler.year_tick(year), 'clinic funds unavailable')
            continue
        healer, household = staff
        if household is None:
            db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person)
                DO UPDATE SET amount=personal_savings.amount+excluded.amount''', (healer, wages))
        else:
            db.execute('UPDATE households SET savings=savings+? WHERE id=?', (wages, household))
        places = max(2, condition // 8)
        db.execute('INSERT INTO clinic_operations VALUES(?,?,?,?,?,?,?)',
                   (facility, year, healer, wages, supplies, places, 'operating'))
        labor_capacity.record_service(db, year, healer, 'civic facility operations',
                                      'clinic operation', facility, paid=True)


def facility(db, town):
    """Facility.

    Parameters: db, town.
    """
    row = db.execute('''SELECT id FROM civic_facilities WHERE settlement=?
        AND building='Dispensary' AND closed IS NULL ORDER BY condition DESC,id LIMIT 1''', (town,)).fetchone()
    return row[0] if row else None


def slots(db, town, year, service):
    """Slots.

    Parameters: db, town, year, service.
    """
    identity = facility(db, town)
    if identity is None or facility_access.policy(db, identity, service, year) == 'closed':
        return 0
    row = db.execute('''SELECT o.slots-(SELECT count(*) FROM clinic_admissions u
            WHERE u.facility=o.facility AND u.year=o.year)
        FROM clinic_operations o WHERE o.facility=? AND o.year=?''',
                     (identity, year)).fetchone()
    return max(0, row[0]) if row else 0


def admit(db, town, year, service, subject, person, provider):
    """Admit.

    Parameters: db, town, year, service, subject, person, provider.
    """
    identity = facility(db, town)
    if identity is None or slots(db, town, year, service) < 1:
        return False
    if not facility_access.decide(db, identity, service, year, subject, person):
        return False
    db.execute('''INSERT INTO clinic_service_uses
        (facility,year,service,subject,person,provider) VALUES(?,?,?,?,?,?)''',
               (identity, year, service, subject, person, provider))
    return True


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT
        o.facility,
        o.year,
        o.healer,
        o.wages,
        o.supplies,
        o.slots,
        o.reason
    FROM clinic_operations o JOIN civic_facilities f ON f.id=o.facility
        WHERE f.settlement=? ORDER BY o.year DESC,o.facility LIMIT 16 OFFSET ?''',
                      (town, (page - 1) * 15)).fetchall()
    for facility_id, year, healer, wages, supplies, places, reason in rows[:15]:
        used = db.execute('SELECT count(*) FROM clinic_admissions WHERE facility=? AND year=?',
                          (facility_id, year)).fetchone()[0]
        print(f'{year} | dispensary #{facility_id} | healer {healer or "-"} | '
              f'{used}/{places} service places | wages {wages} | supplies {supplies} | {reason}')
        for service, count in db.execute('''SELECT service,count(*) FROM clinic_admissions
            WHERE facility=? AND year=? GROUP BY service ORDER BY service''', (facility_id, year)):
            print(f'  {service}: {count}')
    if len(rows) > 15:
        print(f'More clinic operations on page {page+1}.')
