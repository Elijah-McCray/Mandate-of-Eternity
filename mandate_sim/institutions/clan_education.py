"""Funded ancestral-hall study and the transmission of family records."""

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.economy import labor_capacity


SCHEMA = """
CREATE TABLE hall_students(
    id INTEGER PRIMARY KEY, clan INTEGER NOT NULL REFERENCES ancestral_halls(clan),
    person INTEGER NOT NULL REFERENCES people(id), tutor INTEGER NOT NULL REFERENCES people(id),
    began INTEGER NOT NULL, due INTEGER NOT NULL, learning INTEGER NOT NULL DEFAULT 0,
    completed INTEGER, outcome TEXT CHECK(outcome IN ('graduated','interrupted','withdrawn')),
    UNIQUE(clan,person,began)
);
CREATE UNIQUE INDEX current_hall_tutor ON hall_students(person) WHERE completed IS NULL;
CREATE TABLE hall_lessons(
    student INTEGER NOT NULL REFERENCES hall_students(id), ancestor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, gained INTEGER NOT NULL CHECK(gained>0), PRIMARY KEY(student,year)
);
CREATE TABLE hall_grants(
    student INTEGER PRIMARY KEY REFERENCES hall_students(id), year INTEGER NOT NULL,
    paid INTEGER NOT NULL CHECK(paid>0)
);
"""


def tutor_for(db, clan, home, year):
    """Tutor for.

    Parameters: db, clan, home, year.
    """
    return db.execute('''SELECT p.id FROM memberships m JOIN people p ON p.id=m.person
      LEFT JOIN academic_profiles a ON a.person=p.id LEFT JOIN clan_pedigrees g ON g.clan=m.organization AND g.person=p.id
      WHERE m.organization=? AND p.home=? AND p.death IS NULL AND p.birth<=?-30
         AND (a.literacy>=45 OR p.comprehension>=66) AND NOT EXISTS (
             SELECT 1 FROM away_residents x WHERE x.person=p.id)
      ORDER BY p.comprehension+coalesce(a.literacy,0)+8*(g.person IS NOT NULL) DESC,p.id LIMIT 1''',
                      (clan, home, year)).fetchone()


def recruit(db, year):
    """Recruit.

    Parameters: db, year.
    """
    halls = db.execute('''SELECT
        h.clan,
        h.settlement,
        t.balance
    FROM ancestral_halls h
        JOIN clan_treasuries t ON t.clan=h.clan JOIN settlements s ON s.id=h.settlement
        WHERE h.closed IS NULL AND t.balance>=10 AND s.shortage=0 AND (h.clan+?)%4=0
          AND EXISTS (SELECT 1 FROM hall_records r WHERE r.clan=h.clan)
        ORDER BY h.clan''', (year,)).fetchall()
    for clan, home, balance in halls:
        teacher = tutor_for(db, clan, home, year)
        if teacher is None:
            continue
        if not labor_capacity.service_slots(db, year, [teacher[0]], 'ancestral instruction', 6):
            continue
        pupil = db.execute('''SELECT p.id FROM memberships m JOIN people p ON p.id=m.person
            LEFT JOIN clan_pedigrees k ON k.clan=m.organization AND k.person=p.id
            WHERE m.organization=? AND p.home=? AND p.death IS NULL AND p.birth BETWEEN ?-22 AND ?-12
              AND NOT EXISTS (SELECT 1 FROM hall_students r WHERE r.person=p.id AND
                  (r.completed IS NULL OR r.outcome='graduated' OR r.began>=?-6))
            ORDER BY (k.person IS NOT NULL) DESC,p.comprehension DESC,p.id LIMIT 1''', (clan, home, year, year, year)).fetchone()
        if pupil is None:
            continue
        pid = pupil[0]
        student = db.execute('''INSERT INTO hall_students(clan,person,tutor,began,due)
            VALUES(?,?,?,?,?)''', (clan, pid, teacher[0], year, year + 3)).lastrowid
        amount = min(3, balance // 5)
        db.execute('UPDATE clan_treasuries SET balance=balance-? WHERE clan=?', (amount, clan))
        db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person) DO UPDATE
            SET amount=personal_savings.amount+excluded.amount''', (pid, amount))
        db.execute('INSERT INTO hall_grants VALUES(?,?,?)', (student, year, amount))
        labor_capacity.record_service(db, year, teacher[0], 'ancestral instruction',
                                      'hall enrollment', student)
        record(db, year, 'hall_student_enrolled', pid,
               f'Entered ancestral-hall study with person #{teacher[0]} in clan #{clan}')


def finish(db, year, student, person, outcome):
    """Finish.

    Parameters: db, year, student, person, outcome.
    """
    db.execute('UPDATE hall_students SET completed=?,outcome=? WHERE id=?', (year, outcome, student))
    record(db, year, 'hall_study_' + outcome, person,
           f'Ancestral-hall enrollment #{student} {outcome}')


def teach(world, year):
    """Teach.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    rows = db.execute('''SELECT
        r.id,
        r.clan,
        r.person,
        r.tutor,
        r.due,
        r.learning,
        p.home,
        p.death,
        p.comprehension,
        h.settlement,
        h.closed,
        t.home,
        t.death,
        t.comprehension
    FROM hall_students r JOIN ancestral_halls h ON h.clan=r.clan JOIN people p ON p.id=r.person
        JOIN people t ON t.id=r.tutor WHERE r.completed IS NULL AND r.began<? ORDER BY r.id''', (year,)).fetchall()
    for identity, clan, pid, tutor, due, learning, home, death, skill, clanhome, closed, teacher_home, teacher_dead, experience in rows:
        if death is not None or closed is not None or home != clanhome:
            finish(db, year, identity, pid, 'interrupted')
            continue
        if teacher_dead is not None or teacher_home != home:
            successor = tutor_for(db, clan, home, year)
            if successor is None:
                finish(db, year, identity, pid, 'withdrawn')
                continue
            tutor = successor[0]
            experience = db.execute(
                'SELECT comprehension FROM people WHERE id=?', (tutor,)).fetchone()[0]
            db.execute('UPDATE hall_students SET tutor=? WHERE id=?', (tutor, identity))
        ancestor = db.execute('''SELECT r.ancestor FROM hall_records r WHERE r.clan=?
            AND NOT EXISTS (SELECT 1 FROM hall_lessons l WHERE l.student=? AND l.ancestor=r.ancestor)
            ORDER BY r.entered,r.ancestor LIMIT 1''', (clan, identity)).fetchone()
        if ancestor and labor_capacity.service_slots(db, year, [tutor], 'ancestral instruction', 6):
            amount = 2 + skill // 17 + experience // 25 + \
                rng_for(seed, 'hall-lesson', identity, year).randrange(4)
            learning += amount
            db.execute('INSERT INTO hall_lessons VALUES(?,?,?,?)',
                       (identity, ancestor[0], year, amount))
            db.execute('UPDATE hall_students SET learning=? WHERE id=?', (learning, identity))
            db.execute('''UPDATE school_enrollment SET learning=learning+?
                WHERE person=? AND departed IS NULL''', (max(1, amount // 4), pid))
            labor_capacity.record_service(db, year, tutor, 'ancestral instruction',
                                          'hall lesson', identity)
        if year >= due:
            finish(db, year, identity, pid, 'graduated' if learning >= 12 else 'withdrawn')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    teach(world, year)
    recruit(world.db, year)


def inspect(db, clan):
    """Inspect.

    Parameters: db, clan.
    """
    for identity, person, tutor, began, due, learning, outcome in db.execute('''SELECT
        id,
        person,
        tutor,
        began,
        due,
        learning,
        outcome
    FROM hall_students WHERE clan=? ORDER BY began DESC,id DESC LIMIT 25''', (clan,)):
        print(f'Ancestral study #{identity} | student #{person} | tutor #{tutor} | began {began} | knowledge {learning}' +
              (f' | {outcome}' if outcome else f' | due {due}'))
