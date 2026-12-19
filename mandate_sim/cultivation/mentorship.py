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

# A completed discipleship is not enough evidence to explain why a living
# transmission ended.  Keep the availability fact separate from the result so
# a pupil's already learned technique is never erased or recast as knowledge
# they did not receive.
OUTCOME_MIGRATION_SCHEMA = """
CREATE TABLE IF NOT EXISTS discipleship_outcomes(
    discipleship INTEGER PRIMARY KEY REFERENCES discipleships(id),
    year INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('graduated','interrupted','withdrawn')),
    cause_code TEXT NOT NULL CHECK(cause_code IN (
        'mastery_reached','review_due','mentor_death','student_death',
        'mentor_relocated','student_relocated','mentor_unavailable',
        'student_unavailable','mentor_retired','manual_withdrawal'
    )),
    mentor INTEGER NOT NULL REFERENCES people(id),
    student INTEGER NOT NULL REFERENCES people(id),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    prior_progress INTEGER NOT NULL CHECK(prior_progress BETWEEN 0 AND 100),
    retained_mastery INTEGER NOT NULL CHECK(retained_mastery BETWEEN 0 AND 100),
    detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS discipleship_outcome_history
    ON discipleship_outcomes(mentor,year DESC,discipleship DESC);
CREATE TABLE IF NOT EXISTS mentor_retirements(
    mentor INTEGER PRIMARY KEY REFERENCES people(id),
    retired_year INTEGER NOT NULL,
    reason TEXT NOT NULL,
    recorded_by TEXT NOT NULL DEFAULT 'local decision'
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
    retired = db.execute('SELECT retired_year FROM mentor_retirements WHERE mentor=?', (mentor,)).fetchone()
    if retired is not None and retired[0] <= year:
        raise ValueError('A retired mentor cannot begin a new discipleship')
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
          AND NOT EXISTS (SELECT 1 FROM mentor_retirements r
                          WHERE r.mentor=p.id AND r.retired_year<=?)
          AND (SELECT count(*) FROM discipleships d WHERE d.mentor=p.id AND d.ended IS NULL)<2
        ORDER BY p.home,a.mastery DESC,p.id,a.technique''', (year, year, year)).fetchall()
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


def finish(db, year, identity, student, mentor, outcome, cause_code=None, detail=None):
    """Finish.

    Parameters: db, year, identity, student, mentor, outcome.
    """
    row = db.execute('SELECT technique,progress FROM discipleships WHERE id=?', (identity,)).fetchone()
    if row is None:
        return
    technique, progress = row
    retained = db.execute('SELECT coalesce(mastery,0) FROM knowledge WHERE person=? AND technique=?',
                          (student, technique)).fetchone()[0]
    if cause_code is None:
        cause_code = 'mastery_reached' if outcome == 'graduated' else 'review_due'
    if detail is None:
        detail = f'Discipleship closed because {cause_code.replace("_", " ")}.'
    db.execute('UPDATE discipleships SET ended=?,result=? WHERE id=? AND ended IS NULL',
               (year, outcome, identity))
    db.execute('''INSERT OR IGNORE INTO discipleship_outcomes
                  (discipleship,year,outcome,cause_code,mentor,student,technique,
                   prior_progress,retained_mastery,detail)
                  VALUES(?,?,?,?,?,?,?,?,?,?)''',
               (identity, year, outcome, cause_code, mentor, student, technique,
                progress, retained, detail))
    record(db, year, 'discipleship_' + outcome, student,
           f'Discipleship #{identity} with person #{mentor} {outcome}')
    if outcome == 'graduated':
        db.execute('UPDATE npc_state SET reputation=min(100,reputation+4) WHERE person=?', (mentor,))


def retire(db, year, mentor, reason, recorded_by='local decision'):
    """Record an explicit retirement; the next guide pass closes only open lessons."""
    person = db.execute('SELECT death FROM people WHERE id=?', (mentor,)).fetchone()
    if person is None:
        raise ValueError('Unknown mentor')
    if person[0] is not None:
        raise ValueError('A deceased mentor cannot retire')
    if not reason or not reason.strip():
        raise ValueError('Mentor retirement requires a recorded reason')
    db.execute('''INSERT INTO mentor_retirements(mentor,retired_year,reason,recorded_by)
                  VALUES(?,?,?,?)
                  ON CONFLICT(mentor) DO NOTHING''',
               (mentor, year, reason.strip(), recorded_by))


def guide(world, year):
    """Guide.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    candidates = db.execute('''SELECT d.id,d.mentor,d.student,d.technique,d.due,d.progress,a.death,b.death,a.home,
        b.home,t.difficulty,b.comprehension,coalesce(m.mastery,0),s.shortage,
        r.retired_year
        FROM discipleships d JOIN people a ON a.id=d.mentor JOIN people b ON b.id=d.student
        JOIN settlements s ON s.id=b.home JOIN techniques t ON t.id=d.technique
        LEFT JOIN knowledge m ON m.person=a.id AND m.technique=d.technique
        LEFT JOIN mentor_retirements r ON r.mentor=d.mentor
        WHERE d.ended IS NULL ORDER BY d.id''').fetchall()
    for identity, mentor, student, technique, due, progress, mentor_dead, student_dead, mentor_home, home, difficulty, skill, mastery, shortage, retired in candidates:
        if mentor_dead is not None:
            finish(db, year, identity, student, mentor, 'interrupted', 'mentor_death',
                   'Teacher died; future lessons ended while learned mastery remained.')
            continue
        if student_dead is not None:
            finish(db, year, identity, student, mentor, 'interrupted', 'student_death',
                   'Student died before the scheduled transmission finished.')
            continue
        if retired is not None and retired <= year:
            finish(db, year, identity, student, mentor, 'interrupted', 'mentor_retired',
                   'Teacher retired from new guided lessons; prior instruction remains recorded.')
            continue
        if mentor_home != home:
            finish(db, year, identity, student, mentor, 'interrupted', 'mentor_relocated',
                   'Teacher no longer shares the student\'s local instruction site.')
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
            finish(db, year, identity, student, mentor, 'graduated', 'mastery_reached',
                   'Student reached the recorded mastery threshold through guided practice.')
        elif due <= year:
            finish(db, year, identity, student, mentor, 'withdrawn', 'review_due',
                   'The scheduled instruction term elapsed before the mastery threshold was reached.')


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


def inspect_outcomes(db, page=1):
    """Show dated causal closures without claiming lost learned knowledge."""
    from mandate_sim.runtime.registry import page_rows
    for identity, year, outcome, cause, mentor, student, technique, progress, retained, detail in page_rows(
        db, '''SELECT discipleship,year,outcome,cause_code,mentor,student,technique,
                      prior_progress,retained_mastery,detail
               FROM discipleship_outcomes ORDER BY year DESC,discipleship DESC''', (), page):
        print(f'Discipleship #{identity} yr {year} | {outcome} ({cause}) | teacher #{mentor}, '
              f'student #{student}, technique #{technique} | progress {progress}, retained {retained} | {detail}')
