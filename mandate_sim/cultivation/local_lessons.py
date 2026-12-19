"""Schedule local cultivation instruction with an identified living source."""

from mandate_sim.runtime import reservations, scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE local_technique_lessons(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    pupil INTEGER NOT NULL REFERENCES people(id),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    closed_tick INTEGER CHECK(closed_tick>=0), outcome TEXT,
    CHECK((closed_tick IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX current_local_pupil ON local_technique_lessons(pupil) WHERE closed_tick IS NULL;
CREATE INDEX local_lesson_pupil_history ON local_technique_lessons(pupil,work DESC);
"""


def schedule(db, year, site, teacher, pupil, technique):
    """Schedule.

    Parameters: db, year, site, teacher, pupil, technique.
    """
    from mandate_sim.cultivation import cultivation

    now = scheduler.year_tick(year)
    duration = scheduler.DAYS_PER_YEAR // 6
    db.execute('SAVEPOINT local_technique_lesson')
    try:
        if teacher == pupil or tasks.obstacle(db, pupil, site) or db.execute(
            'SELECT 1 FROM local_technique_lessons WHERE pupil=? AND closed_tick IS NULL', (pupil,)
        ).fetchone():
            return False
        prereq = db.execute("""SELECT
            p.birth,
            p.root,
            p.physique,
            p.comprehension,
            p.bone,
            t.affinity,
            t.difficulty,
            k.mastery
        FROM people p
            JOIN techniques t ON t.id=?
            JOIN knowledge k ON k.person=? AND k.technique=t.id
            WHERE p.id=? AND t.lost_year IS NULL""", (technique, teacher, pupil)).fetchone()
        if prereq is None:
            return False
        birth, root, physique, mind, bone, affinity, difficulty, mastery = prereq
        if (year - birth < 14 or mastery < 35 or mind + mastery + bone * 8 < difficulty or
                not cultivation.compatible(root, physique, affinity)):
            return False
        work = tasks.start(db, actor=teacher, site=site, activity='teach local technique', slot='instruction',
                           now=now, duration=duration, context={
                               'pupil': pupil, 'technique': technique},
                           motive='teach an eligible local pupil')
        if not work or not reservations.acquire(db, pupil, 'instruction', 'work', work,
                                                'local cultivation instruction', now, now + duration):
            raise tasks.Unavailable('Instructor or pupil unavailable')
        db.execute('INSERT INTO local_technique_lessons(work,pupil,technique) VALUES(?,?,?)',
                   (work, pupil, technique))
        return True
    except tasks.Unavailable:
        db.execute('ROLLBACK TO local_technique_lesson')
        return False
    finally:
        db.execute('RELEASE local_technique_lesson')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    from mandate_sim.cultivation import cultivation

    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        l.pupil,
        l.technique,
        p.birth,
        p.root,
        p.physique,
        p.comprehension,
        p.bone,
        t.affinity,
        t.difficulty,
        k.mastery
    FROM local_technique_lessons l
        JOIN people p ON p.id=l.pupil JOIN techniques t ON t.id=l.technique
        JOIN knowledge k ON k.person=? AND k.technique=l.technique
        WHERE l.work=? AND l.closed_tick IS NULL AND t.lost_year IS NULL""",
                     (order.actor, order.id)).fetchone()
    if row is None:
        return tasks.Outcome('Instruction source expired', 'interrupted', 0)
    pupil, technique, birth, root, physique, mind, bone, affinity, difficulty, mastery = row
    if (tasks.obstacle(db, pupil, order.site) or year - birth < 14 or mastery < 35 or
            mind + mastery + bone * 8 < difficulty or not cultivation.compatible(root, physique, affinity)):
        return tasks.Outcome('Instruction prerequisites changed', 'interrupted', 0)
    if not cultivation.learn(db, year, pupil, technique, source=order.actor):
        return tasks.Outcome('Pupil already learned this technique', 'interrupted', 0)
    db.execute('UPDATE knowledge SET mastery=min(100,mastery+1) WHERE person=? AND technique=?',
               (order.actor, technique))
    record(db, year, 'local_technique_lesson_completed', order.actor,
           f'Lesson work #{order.id} taught technique #{technique} to pupil #{pupil}')
    return tasks.Outcome(f'Pupil #{pupil} learned technique #{technique}')


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    row = db.execute('SELECT pupil FROM local_technique_lessons WHERE work=? AND closed_tick IS NULL',
                     (order.id,)).fetchone()
    if row:
        reservations.release(db, row[0], 'instruction', 'work', order.id, tick, status)
        db.execute('UPDATE local_technique_lessons SET closed_tick=?,outcome=? WHERE work=?',
                   (tick, status, order.id))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for work, teacher, pupil, technique, due, outcome, result in page_rows(db, """
        SELECT l.work,w.actor,l.pupil,l.technique,w.due,l.outcome,w.result
        FROM local_technique_lessons l JOIN work_orders w ON w.id=l.work
        WHERE l.pupil=? OR w.actor=? ORDER BY l.work DESC
    """, (person, person), page):
        print(f'Work #{work} | teacher #{teacher} | pupil #{pupil} | technique #{technique} '
              f'| due {due} | {outcome or "scheduled"}' + (f' | {result}' if result else ''))
