"""Persistent school applications, attendance and capacity-aware admissions."""

from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE school_applications(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    school INTEGER NOT NULL REFERENCES schools(id), requested INTEGER NOT NULL, expires INTEGER NOT NULL,
    priority INTEGER NOT NULL CHECK(priority>=0), closed INTEGER,
    outcome TEXT CHECK(outcome IN ('admitted','expired','withdrawn')),
    CHECK(expires>=requested), CHECK((closed IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX pending_school_application ON school_applications(person) WHERE closed IS NULL;
CREATE INDEX school_application_queue ON school_applications(school,requested,id) WHERE closed IS NULL;
CREATE TABLE school_attendance(
    person INTEGER NOT NULL, enrollment INTEGER NOT NULL, year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('present','absent','cancelled')), reason TEXT NOT NULL,
    PRIMARY KEY(person,enrollment,year), FOREIGN KEY(person,enrollment) REFERENCES school_enrollment(person,started)
);
"""


def attend(db, school, person, year, seed, *, capacity_reason=None):
    """Attend.

    Parameters: db, school, person, year, seed, capacity_reason.
    """
    row = db.execute('''SELECT e.started,p.death,p.home,s.settlement,h.death,
        EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL),
        EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id),
        EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=h.id AND i.resolved IS NULL)
        FROM school_enrollment e JOIN schools s ON s.id=e.school JOIN people p ON p.id=e.person
        JOIN people h ON h.id=s.head WHERE e.school=? AND e.person=? AND e.departed IS NULL''',
                     (school, person)).fetchone()
    if not row:
        return False
    started, death, home, town, head_death, ill, away, head_ill = row
    if db.execute('SELECT status FROM school_attendance WHERE person=? AND enrollment=? AND year=?',
                  (person, started, year)).fetchone():
        raise ValueError('Attendance already recorded for this year')
    from mandate_sim.economy import facility_access, facility_operations
    facility = facility_operations.school_facility(db, town)
    access = facility is None or facility_access.decide(
        db, facility, 'instruction', year, person, person)
    unavailable = not access or death is not None or home != town or head_death is not None or head_ill
    cancelled = unavailable or capacity_reason is not None
    reason = ('school unavailable' if unavailable else capacity_reason if cancelled
              else 'illness' if ill else 'travel' if away else None)
    if not reason and rng_for(seed, 'attendance', person, school, year).randrange(100) < 4:
        reason = 'household obligations'
    status = 'cancelled' if cancelled else 'absent' if reason else 'present'
    db.execute('INSERT INTO school_attendance VALUES(?,?,?,?,?)',
               (person, started, year, status, reason or 'attended'))
    if status == 'absent':
        missed = db.execute('''SELECT count(*) FROM school_attendance WHERE person=? AND enrollment=?
            AND year BETWEEN ? AND ? AND status='absent' ''', (person, started, year - 1, year)).fetchone()[0]
        if missed >= 2:
            db.execute('UPDATE school_enrollment SET departed=? WHERE person=? AND started=?',
                       (year, person, started))
            record(db, year, 'school_attendance_withdrawal', person,
                   f'Enrollment at school #{school} ended after absences')
    return status == 'present'


def apply(db, year, seed):
    """Apply.

    Parameters: db, year, seed.
    """
    db.execute('''UPDATE school_applications SET closed=?,outcome=CASE WHEN expires<? THEN 'expired'
        ELSE 'withdrawn' END WHERE closed IS NULL AND (expires<? OR EXISTS(
        SELECT 1 FROM people p JOIN schools s ON s.id=school_applications.school
        WHERE p.id=school_applications.person AND (p.death IS NOT NULL OR p.home<>s.settlement
          OR s.closed IS NOT NULL OR ?-p.birth>15)))''', (year, year, year, year))
    rows = db.execute('''SELECT p.id,s.id,coalesce((SELECT count(*) FROM household_members m
        WHERE m.household=h.id AND m.departed IS NULL AND m.role='child'),0)
        FROM people p JOIN schools s ON s.settlement=p.home AND s.closed IS NULL
        JOIN settlements t ON t.id=s.settlement LEFT JOIN household_members m ON m.person=p.id AND m.departed IS NULL
        LEFT JOIN households h ON h.id=m.household
        WHERE p.death IS NULL AND ?-p.birth BETWEEN 8 AND 13 AND t.shortage=0
          AND NOT EXISTS(SELECT 1 FROM academic_profiles a WHERE a.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM school_enrollment e WHERE e.person=p.id
              AND (e.departed IS NULL OR e.departed>?))
          AND NOT EXISTS(SELECT 1 FROM school_transfers q WHERE q.person=p.id AND q.closed IS NULL)
          AND NOT EXISTS(SELECT 1 FROM school_applications q WHERE q.person=p.id AND q.closed IS NULL)
        ORDER BY s.id,p.id''', (year, year - 2)).fetchall()
    for person, school, children in rows:
        priority = min(10, children) + rng_for(seed, 'school-priority', person, year).randrange(3)
        db.execute('''INSERT INTO school_applications(person,school,requested,expires,priority)
            VALUES(?,?,?,?,?)''', (person, school, year, year + 3, priority))


def admit(db, year, capacity):
    """Admit.

    Parameters: db, year, capacity.
    """
    from mandate_sim.economy.ordinary_goods import school_desks

    schools = db.execute('''SELECT d.id,s.population,coalesce(f.condition,0) FROM schools d
        JOIN settlements s ON s.id=d.settlement LEFT JOIN civic_facilities f ON f.settlement=s.id
        AND f.building='Trade School' AND f.closed IS NULL
        WHERE d.closed IS NULL AND s.shortage=0 ORDER BY d.id''').fetchall()
    for school, population, facility in schools:
        enrolled = db.execute('SELECT count(*) FROM school_enrollment WHERE school=? AND departed IS NULL',
                              (school,)).fetchone()[0]
        places = max(0, capacity(population, facility) +
                     min(3, school_desks(db, school)) - enrolled)
        queue = db.execute('''SELECT
            q.id,
            q.person
        FROM school_applications q JOIN people p ON p.id=q.person
            JOIN schools s ON s.id=q.school WHERE q.school=? AND q.closed IS NULL AND p.death IS NULL
            AND p.home=s.settlement AND NOT EXISTS(SELECT 1 FROM school_enrollment e
                WHERE e.person=p.id AND e.departed IS NULL)
            ORDER BY q.requested,q.priority DESC,q.id LIMIT ?''', (school, places)).fetchall()
        for application, person in queue:
            db.execute('INSERT INTO school_enrollment(person,school,started,finish) VALUES(?,?,?,?)',
                       (person, school, year, year + 3))
            db.execute(
                "UPDATE school_applications SET closed=?,outcome='admitted' WHERE id=?", (year, application))
            record(db, year, 'school_admitted', person,
                   f'Admitted to school #{school} from application #{application}')


def inspect(db, school, page=1):
    """Inspect.

    Parameters: db, school, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, person, requested, expires, closed, outcome in db.execute('''SELECT
        id,
        person,
        requested,
        expires,
        closed,
        outcome
    FROM school_applications WHERE school=? ORDER BY requested DESC,id DESC LIMIT 15 OFFSET ?''',
                                                                            (school, (page - 1) * 15)):
        print(
            f'Application #{identity} | pupil #{person} | {requested} to {closed or expires} | {outcome or "waiting"}')
