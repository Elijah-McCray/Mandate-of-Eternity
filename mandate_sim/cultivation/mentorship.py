"""Individual cultivation discipleships and recurring guided practice."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.cultivation import compatible, learn
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE discipleships(
    id INTEGER PRIMARY KEY, mentor INTEGER NOT NULL REFERENCES people(id),
    student INTEGER NOT NULL REFERENCES people(id), technique INTEGER NOT NULL REFERENCES techniques(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), founded INTEGER NOT NULL,
    due INTEGER NOT NULL, progress INTEGER NOT NULL CHECK(progress BETWEEN 0 AND 100),
    ended INTEGER, result TEXT CHECK(result IN ('graduated','interrupted','withdrawn')),
    CHECK(mentor<>student),
    CHECK((ended IS NULL AND result IS NULL) OR (ended IS NOT NULL AND result IS NOT NULL))
);
CREATE UNIQUE INDEX active_discipleship_student ON discipleships(student) WHERE ended IS NULL;
CREATE INDEX disciples_by_mentor ON discipleships(mentor,ended);
CREATE TABLE guided_practice(
    discipleship INTEGER NOT NULL REFERENCES discipleships(id), year INTEGER NOT NULL,
    gain INTEGER NOT NULL CHECK(gain>=0), mastery INTEGER NOT NULL CHECK(mastery BETWEEN 0 AND 100),
    PRIMARY KEY(discipleship,year)
);
"""

ACCESS_SCHEMA = """
CREATE TABLE discipleship_access_evidence(
    discipleship INTEGER PRIMARY KEY REFERENCES discipleships(id),
    access_type TEXT NOT NULL CHECK(access_type IN ('private','gift referral','sect sponsored')),
    year INTEGER NOT NULL,
    mentor INTEGER NOT NULL REFERENCES people(id),
    student INTEGER NOT NULL REFERENCES people(id),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    prior_mastery INTEGER NOT NULL CHECK(prior_mastery BETWEEN 0 AND 100),
    starting_mastery INTEGER NOT NULL CHECK(starting_mastery BETWEEN 0 AND 100),
    student_age INTEGER NOT NULL,
    comprehension INTEGER NOT NULL,
    loyalty INTEGER NOT NULL,
    root INTEGER NOT NULL,
    physique INTEGER NOT NULL,
    technique_affinity INTEGER NOT NULL,
    technique_difficulty INTEGER NOT NULL,
    mentor_mastery INTEGER NOT NULL CHECK(mentor_mastery BETWEEN 0 AND 100)
);
CREATE INDEX discipleship_access_student ON discipleship_access_evidence(student,year DESC);
"""


def cohort(db, home, year):
    """Cohort.

    Parameters: db, home, year.
    """
    return db.execute('''SELECT
        p.id,
        p.root,
        p.physique,
        p.comprehension,
        p.loyalty
    FROM people p WHERE p.home=? AND p.death IS NULL AND p.birth BETWEEN ?-38 AND ?-15
          AND (p.root>0 OR p.physique>0) AND p.comprehension>=46
          AND NOT EXISTS (SELECT 1 FROM discipleships d WHERE d.student=p.id AND
              (d.ended IS NULL OR d.ended>=?-9))
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
        ORDER BY (p.id*8389+?*601)%100003,p.id LIMIT 12''', (home, year, year, year, year)).fetchall()


def compatible_student(db, mentor, technique, affinity, difficulty, students):
    """Compatible student.

    Parameters: db, mentor, technique, affinity, difficulty, students.
    """
    for pid, root, physique, skill, loyalty in students:
        if pid == mentor or not compatible(root, physique, affinity):
            continue
        if skill + loyalty // 3 < difficulty + 29:
            continue
        knowledge = db.execute(
            'SELECT mastery FROM knowledge WHERE person=? AND technique=?', (pid, technique)).fetchone()
        if knowledge is None or knowledge[0] < 55:
            return pid
    return None


def enroll(db, year, mentor, pupil, technique, home, mastery, access_type='private'):
    """Enroll.

    Parameters: db, year, mentor, pupil, technique, home, mastery, access_type.
    """
    if access_type not in ('private', 'gift referral', 'sect sponsored'):
        raise ValueError('Unknown discipleship access path')
    learned = db.execute(
        'SELECT mastery FROM knowledge WHERE person=? AND technique=?', (pupil, technique)).fetchone()
    starting = learned[0] if learned else max(10, mastery // 5)
    student = db.execute(
        'SELECT birth,comprehension,loyalty,root,physique FROM people WHERE id=?', (pupil,)).fetchone()
    method = db.execute('SELECT affinity,difficulty FROM techniques WHERE id=?',
                        (technique,)).fetchone()
    teacher = db.execute(
        'SELECT mastery FROM knowledge WHERE person=? AND technique=?', (mentor, technique)).fetchone()
    if student is None or method is None or teacher is None:
        raise ValueError('A discipleship requires a living technique teacher and a valid student')
    if learned is None:
        learn(db, year, pupil, technique, mentor, mastery=starting)
    identity = db.execute('''INSERT INTO discipleships(mentor,student,technique,settlement,founded,due,progress)
        VALUES(?,?,?,?,?,?,?)''', (mentor, pupil, technique, home, year, year + 6, starting)).lastrowid
    db.execute('''INSERT INTO discipleship_access_evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
               (identity, access_type, year, mentor, pupil, technique, learned[0] if learned else 0, starting,
                year - student[0], student[1], student[2], student[3], student[4], method[0], method[1], teacher[0]))
    record(db, year, 'disciple_accepted', pupil,
           f'Entered discipleship #{identity} with person #{mentor}')
    return identity


def begin(db, year):
    """Begin.

    Parameters: db, year.
    """
    mentors = db.execute('''SELECT
        a.person,
        p.home,
        a.technique,
        t.affinity,
        t.difficulty,
        a.mastery
    FROM knowledge a JOIN people p ON p.id=a.person JOIN techniques t ON t.id=a.technique
        JOIN settlements s ON s.id=p.home
        WHERE a.mastery>=58 AND p.death IS NULL AND p.realm>=1 AND p.birth<=?-23
          AND p.loyalty>=50 AND s.shortage=0 AND (p.id+?)%4=0
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND (SELECT count(*) FROM discipleships d WHERE d.mentor=p.id AND d.ended IS NULL)<2
        ORDER BY p.home,a.mastery DESC,p.id,a.technique''', (year, year)).fetchall()
    used = set()
    available = {}
    for mentor, home, technique, affinity, difficulty, mastery in mentors:
        if home in used:
            continue
        if home not in available:
            available[home] = cohort(db, home, year)
        students = available[home]
        pupil = compatible_student(db, mentor, technique, affinity, difficulty, students)
        if pupil is None:
            continue
        used.add(home)
        enroll(db, year, mentor, pupil, technique, home, mastery)


def finish(db, year, identity, student, mentor, outcome):
    """Finish.

    Parameters: db, year, identity, student, mentor, outcome.
    """
    db.execute('UPDATE discipleships SET ended=?,result=? WHERE id=?', (year, outcome, identity))
    record(db, year, 'discipleship_' + outcome, student,
           f'Discipleship #{identity} with person #{mentor} {outcome}')
    if outcome == 'graduated':
        db.execute('UPDATE npc_state SET reputation=min(100,reputation+4) WHERE person=?', (mentor,))


def guide(world, year):
    """Guide.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    candidates = db.execute('''SELECT d.id,d.mentor,d.student,d.technique,d.due,d.progress,a.death,b.death,a.home,
        b.home,t.difficulty,b.comprehension,coalesce(m.mastery,0),s.shortage
        FROM discipleships d JOIN people a ON a.id=d.mentor JOIN people b ON b.id=d.student
        JOIN settlements s ON s.id=b.home JOIN techniques t ON t.id=d.technique
        LEFT JOIN knowledge m ON m.person=a.id AND m.technique=d.technique
        WHERE d.ended IS NULL ORDER BY d.id''').fetchall()
    for identity, mentor, student, technique, due, progress, mentor_dead, student_dead, mentor_home, home, difficulty, skill, mastery, shortage in candidates:
        if mentor_dead is not None or student_dead is not None or mentor_home != home:
            finish(db, year, identity, student, mentor, 'interrupted')
            continue
        skip = db.execute('''SELECT 1 FROM away_residents WHERE person IN (?,?)
            UNION ALL SELECT 1 FROM illness_episodes WHERE resolved IS NULL AND person IN (?,?) LIMIT 1''',
                          (mentor, student, mentor, student)).fetchone()
        gain = 0
        if not shortage and not skip:
            rng = rng_for(seed, 'guided-practice', identity, year)
            gain = max(1, 4 + skill // 12 + mastery // 16 - difficulty // 8 + rng.randint(-3, 4))
            db.execute('UPDATE knowledge SET mastery=min(100,mastery+?) WHERE person=? AND technique=?',
                       (gain, student, technique))
            progress = db.execute('SELECT mastery FROM knowledge WHERE person=? AND technique=?',
                                  (student, technique)).fetchone()[0]
            db.execute('UPDATE discipleships SET progress=? WHERE id=?', (progress, identity))
        db.execute('INSERT INTO guided_practice VALUES(?,?,?,?)', (identity, year, gain, progress))
        if progress >= 72:
            finish(db, year, identity, student, mentor, 'graduated')
        elif due <= year:
            finish(db, year, identity, student, mentor, 'withdrawn')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    guide(world, year)
    begin(world.db, year)


def inspect(db, pid):
    """Inspect.

    Parameters: db, pid.
    """
    for identity, teacher, student, method, year, due, progress, outcome in db.execute('''SELECT
        id,
        mentor,
        student,
        technique,
        founded,
        due,
        progress,
        result
    FROM discipleships WHERE mentor=? OR student=?
        ORDER BY founded DESC,id DESC LIMIT 25''', (pid, pid)):
        print(f'Discipleship #{identity} | mentor #{teacher} | student #{student} | technique #{method} '
              f'| began {year} | mastery {progress}' + (f' | {outcome}' if outcome else f' | review due {due}'))
        access = db.execute('''SELECT
            access_type,
            student_age,
            comprehension,
            loyalty,
            root,
            physique,
            technique_affinity,
            technique_difficulty,
            mentor_mastery,
            prior_mastery,
            starting_mastery
        FROM discipleship_access_evidence WHERE discipleship=?''', (identity,)).fetchone()
        if access:
            path, age, comprehension, loyalty, root, physique, affinity, difficulty, teacher, prior, starting = access
            print(f'  Access: {path} | age {age} | comprehension {comprehension}, loyalty {loyalty} '
                  f'| root/physique {root}/{physique} | affinity {affinity}, difficulty {difficulty} '
                  f'| teacher mastery {teacher} | student mastery {prior} to {starting}')
        else:
            print('  Admission basis not retained for this older discipleship.')
