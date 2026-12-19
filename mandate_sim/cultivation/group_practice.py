"""Reserved group attendance shared by lectures and guided practice."""

from mandate_sim.economy import material_holds
from mandate_sim.institutions import written_languages, field_studies
from mandate_sim.runtime import reservations, scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record
from mandate_sim.world import fields, rules


SCHEMA = """
CREATE TABLE practice_groups(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    organization INTEGER NOT NULL REFERENCES organizations(id), method INTEGER NOT NULL REFERENCES techniques(id),
    objective TEXT NOT NULL, script TEXT NOT NULL, capacity INTEGER NOT NULL CHECK(capacity>0),
    minimum INTEGER NOT NULL CHECK(minimum BETWEEN 1 AND capacity),
    notes INTEGER NOT NULL CHECK(notes>=0), closed INTEGER
);
CREATE TABLE group_places(
    work INTEGER NOT NULL REFERENCES practice_groups(work),
    person INTEGER NOT NULL REFERENCES people(id), role TEXT NOT NULL, accepted INTEGER NOT NULL,
    allocated INTEGER NOT NULL CHECK(allocated>=0), reserved INTEGER REFERENCES practice_reservations(id),
    ended INTEGER, result TEXT, PRIMARY KEY(work,person),
    CHECK(accepted IN (0,1) AND (ended IS NULL)=(result IS NULL))
);
CREATE INDEX group_attendance_by_person ON group_places(person,work DESC);
CREATE TABLE group_assessments(
    work INTEGER NOT NULL, person INTEGER NOT NULL, comprehension INTEGER NOT NULL,
    script_skill INTEGER NOT NULL, teacher_skill INTEGER NOT NULL, roll INTEGER NOT NULL,
    insight INTEGER NOT NULL, question TEXT, PRIMARY KEY(work,person),
    FOREIGN KEY(work,person) REFERENCES group_places(work,person)
);
"""


def enroll(db, work, organization, method, objective, capacity, minimum, candidates, *, qi=0):
    """Enroll.

    Parameters: db, work, organization, method, objective, capacity, minimum, candidates, qi.
    """
    order = tasks.lookup(db, work)
    if not order:
        raise ValueError('Cannot enroll participants in inactive work')
    script = written_languages.language(db, order.site)
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    db.execute('INSERT INTO practice_groups VALUES(?,?,?,?,?,?,?,0,NULL)',
               (work, organization, method, objective, script, capacity, minimum))
    enrolled = 0
    for person in dict.fromkeys(candidates):
        if enrolled >= capacity:
            break
        if person == order.actor or tasks.obstacle(db, person, order.site):
            continue
        if qi and db.execute('SELECT 1 FROM path_seals WHERE person=? AND ended IS NULL',
                             (person,)).fetchone():
            continue
        row = db.execute("""SELECT
            ambition,
            loyalty
        FROM people WHERE id=?""", (person,)).fetchone()
        willingness = min(95, 38 + row[0] // 3 + row[1] // 4)
        if rng_for(seed, 'group invitation', work, person).randrange(100) >= willingness:
            db.execute("""INSERT INTO group_places VALUES(?,?,'learner',0,0,NULL,?,'declined')""",
                       (work, person, order.started))
            continue
        db.execute('SAVEPOINT reserve_group_place')
        try:
            if not reservations.acquire(db, person, 'inner practice', 'work', work, objective, order.started, order.due):
                raise tasks.Unavailable('prior commitment')
            tasks.reserve(db, work, person, qi)
            db.execute("""INSERT INTO group_places(work,person,role,accepted,allocated,reserved)
                SELECT ?,?,'learner',1,?,id FROM practice_reservations WHERE person=?
                    AND owner_type='work' AND owner_id=? AND released IS NULL""", (work, person, qi, person, work))
            enrolled += 1
        except tasks.Unavailable:
            db.execute('ROLLBACK TO reserve_group_place')
        finally:
            db.execute('RELEASE reserve_group_place')
    if enrolled >= minimum and objective == 'lecture':
        paper = (enrolled + 3) // 4
        if material_holds.reserve(db, work, 'paper', paper):
            db.execute('UPDATE practice_groups SET notes=? WHERE work=?', (paper, work))
    return enrolled


def depart(db, order, person, tick, reason):
    """Depart.

    Parameters: db, order, person, tick, reason.
    """
    row = db.execute("""SELECT a.minimum FROM practice_groups a JOIN group_places p ON p.work=a.work
        WHERE a.work=? AND p.person=? AND p.accepted=1 AND p.ended IS NULL""",
                     (order.id, person)).fetchone()
    if not row:
        return False
    db.execute('UPDATE group_places SET ended=?,result=? WHERE work=? AND person=?',
               (tick, reason, order.id, person))
    reservations.release(db, person, 'inner practice', 'work', order.id, tick, reason)
    elapsed = max(0, min(tick, order.due) - order.started)
    tasks.settle(db, order.id, tick, 50 * elapsed // (order.due - order.started), person=person)
    remaining = db.execute("""SELECT count(*) FROM group_places
        WHERE work=? AND accepted=1 AND ended IS NULL""", (order.id,)).fetchone()[0]
    record(db, tick // scheduler.DAYS_PER_YEAR, 'practice_group_changed', order.actor,
           f'Work #{order.id} has {remaining} participants after a departure')
    if remaining < row[0]:
        tasks.interrupt(db, order, tick, 'group below minimum attendance')
    return True


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    material_holds.settle(db, order.id, tick, consume=status in ('completed', 'failed'))
    db.execute('UPDATE practice_groups SET closed=? WHERE work=? AND closed IS NULL', (tick, order.id))
    db.execute("""UPDATE group_places AS p SET ended=?,result=CASE WHEN EXISTS(
        SELECT 1 FROM group_assessments a WHERE a.work=p.work AND a.person=p.person)
        THEN 'attended' WHEN ?='completed' THEN 'no longer eligible' ELSE ? END
        WHERE work=? AND ended IS NULL""", (tick, status, status, order.id))


def learning_context(db, order):
    """Learning context.

    Parameters: db, order.
    """
    row = db.execute("""SELECT g.script,g.notes,p.comprehension,
        (SELECT count(*) FROM teaching_sessions s JOIN work_orders w ON w.id=s.work
            WHERE w.actor=p.id AND s.result='held') FROM practice_groups g
        JOIN people p ON p.id=? WHERE g.work=?""", (order.actor, order.id)).fetchone()
    if not row:
        return None
    script, notes, mind, taught = row
    return script, notes, min(100, mind // 2 + min(35, taught * 4) + 15)


def assess(db, order, person, year, context, mind, roll, gain):
    """Assess.

    Parameters: db, order, person, year, context, mind, roll, gain.
    """
    script, notes, teaching = context
    proficiency = written_languages.skill(db, person, script, year)
    question = 'unresolved principle' if not gain and mind >= 55 else None
    db.execute('INSERT INTO group_assessments VALUES(?,?,?,?,?,?,?,?)',
               (order.id, person, mind, proficiency, teaching, roll, gain, question))


def inspect(db, work, page=1):
    """Inspect.

    Parameters: db, work, page.
    """
    row = db.execute("""SELECT
        g.organization,
        g.method,
        g.objective,
        g.capacity,
        g.minimum,
        g.script,
        g.notes,
        w.actor,
        w.started,
        w.due,
        w.status
    FROM practice_groups g
        JOIN work_orders w ON w.id=g.work WHERE g.work=?""", (work,)).fetchone()
    if not row:
        print('No booked group for this work.')
        return
    sect, method, goal, capacity, minimum, script, notes, teacher, start, due, status = row
    print(f'{goal} | sect #{sect} | teacher #{teacher} | technique #{method} | {status}')
    print(f'Ticks {start}-{due} | seats {minimum}-{capacity} | {script} | {notes} paper reserved')
    for person, role, qty, result, score, teacher_skill, roll, insight, question in page_rows(db, """
        SELECT p.person,p.role,p.allocated,p.result,a.script_skill,a.teacher_skill,a.roll,a.insight,a.question
        FROM group_places p LEFT JOIN group_assessments a ON a.work=p.work AND a.person=p.person
        WHERE p.work=? ORDER BY p.accepted DESC,p.person""", (work,), page):
        print(f'  #{person} | {role} | {result or "booked"} | {qty} qi')
        if score is not None:
            print(
                f'    Script {score} | instruction {teacher_skill} | roll {roll} | gain {insight} | {question or "-"}')


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    seats = rules.get(db, 'group-practice-seats')
    if not seats:
        return
    teachers = db.execute("""SELECT
        o.id,
        o.home,
        p.id,
        k.technique,
        k.mastery
    FROM organizations o JOIN memberships m ON m.organization=o.id JOIN people p ON p.id=m.person
        JOIN knowledge k ON k.person=p.id JOIN field_sources f ON f.site=o.home
        WHERE o.kind='sect' AND o.dissolved IS NULL AND p.home=o.home AND p.death IS NULL
          AND k.mastery>=60 AND f.condition>=30 AND f.pollution<55 AND (o.id+?)%3=1
          AND EXISTS(SELECT 1 FROM qi_channels q WHERE q.person=p.id AND q.reserve>=3 AND q.injury<15)
          AND NOT EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
        ORDER BY o.id,k.mastery DESC,p.id,k.technique""", (year,)).fetchall()
    used = set()
    for sect, site, teacher, method, mastery in teachers:
        if site in used:
            continue
        peers = db.execute("""SELECT p.id FROM people p JOIN memberships m ON m.person=p.id
            JOIN knowledge k ON k.person=p.id JOIN techniques t ON t.id=k.technique
            WHERE m.organization=? AND p.home=? AND p.death IS NULL AND p.id<>?
              AND k.technique=? AND k.mastery BETWEEN 15 AND ? AND p.birth<=?-16
              AND (t.affinity IN (0,p.root) OR p.physique>0)
              AND EXISTS(SELECT 1 FROM qi_channels q WHERE q.person=p.id AND q.reserve>=2 AND q.injury<15)
              AND NOT EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
            ORDER BY k.mastery,(p.id*193+?)%100003,p.id LIMIT ?""",
                           (sect, site, teacher, method, mastery - 1, year, year * 731, seats * 3)).fetchall()
        if not peers:
            continue
        tick = scheduler.year_tick(year)
        work = tasks.start(db, actor=teacher, site=site, activity='guided practice', slot='inner practice',
                           now=tick, duration=90, context={'sect': sect, 'method': method}, qi=3,
                           motive='practice a shared method under the guidance of a more experienced member')
        if not work:
            continue
        used.add(site)
        fields.bind(db, work, site, 30, 54)
        if not enroll(db, work, sect, method, 'guided practice', seats, 1, (p[0] for p in peers), qi=2):
            tasks.interrupt(db, tasks.lookup(db, work), tick, 'no eligible practice partners')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    sect, method = order.context['sect'], order.context['method']
    teacher = db.execute("""SELECT k.mastery,coalesce(f.coherence,40),p.comprehension
        FROM practice_groups g JOIN organizations o ON o.id=g.organization
        JOIN memberships m ON m.organization=o.id JOIN people p ON p.id=m.person
        JOIN knowledge k ON k.person=m.person AND k.technique=g.method
        LEFT JOIN technique_forms f ON f.technique=k.technique
        WHERE g.work=? AND g.organization=? AND g.method=? AND o.home=? AND o.dissolved IS NULL
        AND p.id=? AND k.mastery>=60""", (order.id, sect, method, order.site, order.actor)).fetchone()
    if not teacher or not fields.suitable(db, order.id) or not backed(db, order.id, order.actor, 3):
        return tasks.Outcome('guidance or field unavailable', 'interrupted', 10)
    mastery, coherence, mind = teacher
    context = learning_context(db, order)
    roster = db.execute("""SELECT
        p.id,
        p.comprehension,
        k.mastery
    FROM group_places g
        JOIN people p ON p.id=g.person JOIN memberships m ON m.person=p.id AND m.organization=?
        JOIN techniques t ON t.id=? JOIN knowledge k ON k.person=p.id AND k.technique=t.id
        JOIN practice_reservations r ON r.id=g.reserved WHERE g.work=? AND g.accepted=1
        AND g.ended IS NULL AND r.released IS NULL AND r.due>=? AND k.mastery>=15
        AND (t.affinity IN (0,p.root) OR p.physique>0) ORDER BY p.id""",
                        (sect, method, order.id, order.due)).fetchall()
    roster = [row for row in roster if not tasks.obstacle(db, row[0], order.site) and
              backed(db, order.id, row[0], 2)]
    if not roster:
        return tasks.Outcome('all practice partners unavailable', 'interrupted', 20)
    eligible = {row[0] for row in roster}
    for person, in db.execute("""SELECT person FROM group_places
            WHERE work=? AND accepted=1 AND ended IS NULL ORDER BY person""", (order.id,)).fetchall():
        if person not in eligible:
            depart(db, order, person, order.due, 'no longer eligible for guided practice')
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    gained = 0
    for person, skill, prior in roster:
        chance = max(5, min(92, skill // 3 + mind // 5 + coherence //
                     4 + min(10, mastery // 8) - len(roster)))
        roll = rng_for(seed, 'guided practice', order.id, person).randrange(100)
        gain = max(0, min(mastery - prior, 1 + (chance - roll) // 25)) if roll < chance else 0
        if gain:
            db.execute('UPDATE knowledge SET mastery=mastery+? WHERE person=? AND technique=?',
                       (gain, person, method))
            gained += 1
        assess(db, order, person, year, context, skill, roll, gain)
    record(db, year, 'guided_practice', order.actor,
           f'Work #{order.id} improved method #{method} for {gained} of {len(roster)} participants')
    return tasks.Outcome(f'{gained} of {len(roster)} practice partners improved')


def backed(db, work, person, amount):
    """Backed.

    Parameters: db, work, person, amount.
    """
    return db.execute("""SELECT coalesce(sum(e.quantity),0) FROM channel_escrow e
        JOIN qi_channels q ON q.person=e.person AND q.channel=e.channel
        WHERE e.work=? AND e.person=? AND e.released IS NULL AND q.injury<15""",
                      (work, person)).fetchone()[0] >= amount


def questions(db, year):
    """Questions.

    Parameters: db, year.
    """
    for work, site, method, teacher, person, benefit, style in db.execute("""SELECT g.work,w.site,g.method,
            w.actor,a.person,(SELECT sum(CASE WHEN b.insight>0 THEN 1 ELSE -1 END)
            FROM group_assessments b WHERE b.work=g.work),g.objective FROM group_assessments a
            JOIN practice_groups g ON g.work=a.work JOIN work_orders w ON w.id=g.work
            WHERE w.closed BETWEEN ? AND ? AND a.question IS NOT NULL AND NOT EXISTS(
                SELECT 1 FROM applied_observations o WHERE o.source_type='teaching question'
                AND o.source_id=g.work) ORDER BY g.work,a.comprehension DESC,a.person""",
                                                                          (scheduler.year_tick(max(0, year - 2)), scheduler.year_tick(year))).fetchall():
        field_studies.observe(db, year, site, 'instruction', f'method #{method}', style,
                              'teaching question', work, benefit, ('scribe', 'healer'), exclude=(teacher, person))
