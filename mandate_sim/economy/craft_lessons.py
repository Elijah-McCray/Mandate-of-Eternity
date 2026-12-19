"""Transfer general craft skills through documented ordinary work."""

from mandate_sim.economy import production
from mandate_sim.runtime import reservations, scheduler, tasks
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get


SCHEMA = """
CREATE TABLE craft_lessons(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    student INTEGER NOT NULL REFERENCES people(id),
    source_work INTEGER NOT NULL REFERENCES production_orders(work),
    target TEXT NOT NULL,
    closed INTEGER,
    outcome TEXT,
    gain INTEGER NOT NULL DEFAULT 0 CHECK(gain BETWEEN 0 AND 10)
);
CREATE UNIQUE INDEX active_craft_student ON craft_lessons(student) WHERE closed IS NULL;
CREATE INDEX craft_lesson_history ON craft_lessons(student,closed,work);
"""

DISCIPLINES = {
    'wooden stool': 'carpentry', 'writing desk': 'carpentry',
    'building tile': 'masonry', 'woven blanket': 'textiles',
    'account ledger': 'recordkeeping', 'regional map': 'cartography',
}
RELATED = {
    'carpentry': ('masonry',), 'masonry': ('carpentry',),
    'recordkeeping': ('cartography',), 'cartography': ('recordkeeping',),
    'textiles': ('carpentry',),
}


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    if not get(db, 'craft-mentoring'):
        return
    for product, discipline in DISCIPLINES.items():
        sources = db.execute("""SELECT
            o.work,
            o.operator,
            o.site,
            o.quality
        FROM production_orders o
            JOIN process_designs d ON d.id=o.design JOIN people p ON p.id=o.operator
            WHERE d.process=? AND o.outcome='delivered' AND o.quality>=65
              AND o.settled BETWEEN ? AND ? AND p.death IS NULL
              AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id AND w.status='active')
            ORDER BY o.quality DESC,o.settled DESC,o.work DESC LIMIT 100""",
                             (product, year - 5, year)).fetchall()
        for source, teacher, site, quality in sources:
            if tasks.obstacle(db, teacher, site):
                continue
            for target in RELATED[discipline]:
                student = db.execute("""SELECT p.id FROM people p JOIN professional_skills k
                    ON k.person=p.id AND k.discipline=?
                    LEFT JOIN professional_skills t ON t.person=p.id AND t.discipline=?
                    WHERE p.home=? AND p.death IS NULL AND p.birth<=?-18 AND p.id<>?
                      AND k.execution>=15 AND coalesce(t.theory,0)<40
                      AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id AND w.status='active')
                      AND NOT EXISTS(SELECT 1 FROM craft_lessons l WHERE l.student=p.id
                          AND (l.closed IS NULL OR l.closed>=?))
                    ORDER BY p.comprehension DESC,p.id LIMIT 1""",
                                     (target, discipline, site, year, teacher, year - 3)).fetchone()
                if not student or tasks.obstacle(db, student[0], site):
                    continue
                student = student[0]
                now = scheduler.year_tick(year)
                db.execute('SAVEPOINT craft_lesson_plan')
                try:
                    work = tasks.start(db, actor=teacher, site=site, activity='demonstrate craft',
                                       slot='instruction', now=now, duration=scheduler.DAYS_PER_YEAR,
                                       context={'student': student,
                                                'source': source, 'target': discipline},
                                       motive='share observations from completed ordinary work')
                    if not work or not reservations.acquire(db, student, 'instruction', 'work', work,
                                                            'craft demonstration', now, now + scheduler.DAYS_PER_YEAR):
                        raise tasks.Unavailable('Participants unavailable')
                    db.execute('INSERT INTO craft_lessons(work,student,source_work,target) VALUES(?,?,?,?)',
                               (work, student, source, discipline))
                except tasks.Unavailable:
                    db.execute('ROLLBACK TO craft_lesson_plan')
                finally:
                    db.execute('RELEASE craft_lesson_plan')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        l.student,
        l.target,
        o.operator,
        o.site,
        o.quality,
        d.process
    FROM craft_lessons l JOIN production_orders o ON o.work=l.source_work
        JOIN process_designs d ON d.id=o.design WHERE l.work=? AND l.closed IS NULL""",
                     (order.id,)).fetchone()
    if not row:
        return tasks.Outcome('Lesson unavailable', 'interrupted', 0)
    student, target, teacher, site, quality, product = row
    if teacher != order.actor or site != order.site or tasks.obstacle(db, student, site):
        return tasks.Outcome('Lesson interrupted', 'interrupted', 0)
    if product not in DISCIPLINES or DISCIPLINES[product] != target:
        return tasks.Outcome('Source changed', 'interrupted', 0)
    mind = db.execute('SELECT comprehension FROM people WHERE id=?', (student,)).fetchone()[0]
    gain = min(10, max(1, quality // 25 + mind // 25))
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
    ).fetchone():
        principles = db.execute(
            'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
            (site,),
        ).fetchone()[0]
        if principles:
            gain = min(12, gain + min(2, principles))
    db.execute("""INSERT INTO professional_skills(person,discipline,precision,theory,last_work)
        VALUES(?,?,?,?,?) ON CONFLICT(person,discipline) DO UPDATE SET
        precision=min(100,precision+excluded.precision),theory=min(100,theory+excluded.theory),
        last_work=excluded.last_work""", (student, target, gain // 2, gain, year))
    db.execute("""UPDATE professional_skills SET instruction=min(100,instruction+2)
        WHERE person=? AND discipline=?""", (teacher, target))
    db.execute("UPDATE craft_lessons SET closed=?,outcome='learned',gain=? WHERE work=?",
               (year, gain, order.id))
    record(db, year, 'craft_lesson', student,
           f'Learned {target} from work #{order.context["source"]}')
    return tasks.Outcome(f'Ordinary craft observations gained {gain} theory')


def close(db, order, year, status, tick):
    """Close.

    Parameters: db, order, year, status, tick.
    """
    row = db.execute('SELECT student FROM craft_lessons WHERE work=?', (order.id,)).fetchone()
    if row:
        reservations.release(db, row[0], 'instruction', 'work', order.id, tick, status)
    db.execute('UPDATE craft_lessons SET closed=?,outcome=? WHERE work=? AND closed IS NULL',
               (year, status, order.id))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for work, student, source, target, outcome, gain in db.execute("""SELECT
        l.work,
        l.student,
        l.source_work,
        l.target,
        l.outcome,
        l.gain
    FROM craft_lessons l JOIN work_orders w ON w.id=l.work
        WHERE l.student=? OR w.actor=? ORDER BY l.work DESC LIMIT 15 OFFSET ?""",
                                                                   (person, person, (page - 1) * 15)):
        print(
            f'Lesson #{work} | student #{student} | source #{source} | {target} | {outcome or "active"} | gain {gain}')
