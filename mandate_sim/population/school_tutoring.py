"""Short scheduled tutoring sessions for enrolled pupils needing support."""

from mandate_sim.economy import facility_access, facility_operations, material_holds
from mandate_sim.runtime import reservations, scheduler, tasks
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get

SCHEMA = """
CREATE TABLE school_tutoring(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), school INTEGER NOT NULL REFERENCES schools(id),
    pupil INTEGER NOT NULL REFERENCES people(id), enrollment INTEGER NOT NULL,
    paper INTEGER NOT NULL CHECK(paper>0), closed INTEGER, outcome TEXT,
    gain INTEGER NOT NULL DEFAULT 0 CHECK(gain BETWEEN 0 AND 10),
    FOREIGN KEY(pupil,enrollment) REFERENCES school_enrollment(person,started)
);
CREATE UNIQUE INDEX active_school_tutoring ON school_tutoring(school) WHERE closed IS NULL;
CREATE UNIQUE INDEX active_pupil_tutoring ON school_tutoring(pupil) WHERE closed IS NULL;
"""

FACILITY_SCHEMA = """
ALTER TABLE school_tutoring ADD COLUMN facility INTEGER REFERENCES civic_facilities(id);
CREATE INDEX booked_tutoring_facility ON school_tutoring(facility,work) WHERE closed IS NULL;
"""


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    if not get(db, 'school-tutoring'):
        return
    schools = db.execute("""SELECT
        s.id,
        s.settlement,
        s.head
    FROM schools s JOIN settlements t ON t.id=s.settlement
        WHERE s.closed IS NULL AND t.shortage=0 AND NOT EXISTS(
            SELECT 1 FROM school_tutoring q WHERE q.school=s.id AND q.closed IS NULL)
        ORDER BY s.id""").fetchall()
    for school, town, teacher in schools:
        facility = facility_operations.school_facility(db, town)
        if tasks.obstacle(db, teacher, town) or (
            facility is not None and (not facility_operations.slots(db, facility, year) or
                                      facility_access.policy(db, facility, 'tutoring', year) == 'closed')
        ):
            continue
        pupil = db.execute("""SELECT
            e.person,
            e.started
        FROM school_enrollment e JOIN people p ON p.id=e.person
            WHERE e.school=? AND e.departed IS NULL AND p.death IS NULL AND p.home=?
              AND e.learning<45 AND NOT EXISTS(SELECT 1 FROM school_tutoring q WHERE q.pupil=p.id
                  AND (q.closed IS NULL OR (q.enrollment=e.started AND
                    (q.outcome='tutored' OR q.closed>=?))))
            ORDER BY e.learning,e.finish,p.id LIMIT 1""", (school, town, year - 1)).fetchone()
        if not pupil or tasks.obstacle(db, pupil[0], town):
            continue
        person, enrollment = pupil
        now = scheduler.year_tick(year)
        duration = scheduler.DAYS_PER_YEAR // 4
        db.execute('SAVEPOINT school_tutoring_plan')
        try:
            work = tasks.start(db, actor=teacher, site=town, activity='tutor pupil', slot='instruction',
                               now=now, duration=duration, context={
                                   'school': school, 'pupil': person, 'enrollment': enrollment},
                               motive='support an enrolled pupil')
            if not work or not reservations.acquire(db, person, 'instruction', 'work', work, 'school tutoring',
                                                    now, now + duration):
                raise tasks.Unavailable('Participants unavailable')
            if not material_holds.reserve(db, work, 'paper', 1):
                raise tasks.Unavailable('No paper')
            db.execute('''INSERT INTO school_tutoring(work,school,pupil,enrollment,paper,facility)
                VALUES(?,?,?,?,1,?)''', (work, school, person, enrollment, facility))
        except tasks.Unavailable:
            db.execute('ROLLBACK TO school_tutoring_plan')
        finally:
            db.execute('RELEASE school_tutoring_plan')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        q.pupil,
        q.enrollment,
        q.school,
        s.head,
        s.closed,
        p.comprehension,
        q.facility
    FROM school_tutoring q JOIN schools s ON s.id=q.school JOIN people p ON p.id=q.pupil
        JOIN school_enrollment e ON e.person=q.pupil AND e.started=q.enrollment
        WHERE q.work=? AND q.closed IS NULL AND e.departed IS NULL""", (order.id,)).fetchone()
    if not row:
        return tasks.Outcome('Enrollment unavailable', 'interrupted', 0)
    pupil, enrollment, school, head, closed, mind, facility = row
    if closed is not None or head != order.actor or tasks.obstacle(db, pupil, order.site):
        return tasks.Outcome('Tutoring interrupted', 'interrupted', 0)
    if facility is not None and not facility_access.decide(db, facility, 'tutoring', year, order.id, pupil):
        return tasks.Outcome('Instruction access unavailable', 'interrupted', 0)
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='pupil_curricula'"
    ).fetchone():
        retired_curr = db.execute(
            """SELECT 1 FROM pupil_curricula pc JOIN school_curricula sc ON sc.id=pc.curriculum
               WHERE pc.person=? AND pc.enrollment=? AND sc.retired IS NOT NULL""",
            (pupil, enrollment),
        ).fetchone()
        if retired_curr:
            return tasks.Outcome('Assigned curriculum retired', 'interrupted', 0)
    gain = min(10, 3 + mind // 20)
    db.execute('UPDATE school_enrollment SET learning=learning+? WHERE person=? AND started=?',
               (gain, pupil, enrollment))
    db.execute("UPDATE school_tutoring SET closed=?,outcome='tutored',gain=? WHERE work=?",
               (year, gain, order.id))
    record(db, year, 'pupil_tutored', pupil,
           f'Received tutoring at school #{school}, gaining {gain} learning')
    return tasks.Outcome(f'Tutoring gained {gain} learning')


def close(db, order, year, status, tick):
    """Close.

    Parameters: db, order, year, status, tick.
    """
    material_holds.settle(db, order.id, tick, consume=status == 'completed')
    pupil = db.execute('SELECT pupil FROM school_tutoring WHERE work=?', (order.id,)).fetchone()
    if pupil:
        reservations.release(db, pupil[0], 'instruction', 'work', order.id, tick, status)
    db.execute('UPDATE school_tutoring SET closed=?,outcome=? WHERE work=? AND closed IS NULL',
               (year, status, order.id))


def notify_school(db, event):
    """Notify school.

    Parameters: db, event.
    """
    rows = db.execute("""SELECT q.work FROM school_tutoring q JOIN schools s ON s.id=q.school
        JOIN work_orders w ON w.id=q.work WHERE s.id=? AND q.closed IS NULL
        AND w.status='active' AND (s.closed IS NOT NULL OR s.head<>w.actor) ORDER BY q.work""",
                      (event.subject_id,)).fetchall()
    for work, in rows:
        order = tasks.lookup(db, work)
        if order:
            tasks.interrupt(db, order, event.due_tick,
                            f'School closed or instructor replaced at event #{event.payload["source"]}')


def inspect(db, school, page=1):
    """Inspect.

    Parameters: db, school, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for work, pupil, enrollment, outcome, gain, facility in db.execute("""SELECT
        work,
        pupil,
        enrollment,
        outcome,
        gain,
        facility
    FROM school_tutoring WHERE school=? ORDER BY work DESC LIMIT 15 OFFSET ?""", (school, (page - 1) * 15)):
        venue = f'facility #{facility}' if facility is not None else 'no recorded facility'
        print(
            f'Work #{work} | pupil #{pupil} | enrollment {enrollment} | {venue} | {outcome or "scheduled"} | gain {gain}')
