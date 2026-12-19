"""Versioned school curricula with persistent pupil assignments."""

from mandate_sim.economy.workshops import adjust
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE school_curricula(
    id INTEGER PRIMARY KEY, school INTEGER NOT NULL REFERENCES schools(id),
    revision INTEGER NOT NULL CHECK(revision>0), focus TEXT NOT NULL
        CHECK(focus IN ('letters','accounts','medicine','natural studies')),
    author INTEGER REFERENCES people(id), adopted INTEGER NOT NULL, retired INTEGER,
    basis TEXT NOT NULL CHECK(basis IN ('observed','council policy','exam review')),
    UNIQUE(school,revision), CHECK(retired IS NULL OR retired>=adopted)
);
CREATE UNIQUE INDEX current_school_curriculum ON school_curricula(school) WHERE retired IS NULL;
CREATE TABLE pupil_curricula(
    person INTEGER NOT NULL, enrollment INTEGER NOT NULL,
    curriculum INTEGER NOT NULL REFERENCES school_curricula(id),
    assigned INTEGER NOT NULL, PRIMARY KEY(person,enrollment),
    FOREIGN KEY(person,enrollment) REFERENCES school_enrollment(person,started)
);
"""

POLICY_FOCUS = {'granaries': 'natural studies', 'roads': 'accounts',
                'clinics': 'medicine', 'workshops': 'letters'}


def prepare(db, year):
    """Prepare.

    Parameters: db, year.
    """
    schools = db.execute('''SELECT
        s.id,
        s.settlement,
        s.head,
        s.curriculum,
        c.policy,
        t.shortage
    FROM schools s JOIN councils c ON c.settlement=s.settlement
        JOIN settlements t ON t.id=s.settlement WHERE s.closed IS NULL ORDER BY s.id''').fetchall()
    for school, town, head, focus, policy, shortage in schools:
        current = db.execute('''SELECT
            id,
            revision,
            focus,
            adopted
        FROM school_curricula
            WHERE school=? AND retired IS NULL''', (school,)).fetchone()
        if current is None:
            db.execute('''INSERT INTO school_curricula(school,revision,focus,author,adopted,basis)
                VALUES(?,1,?,NULL,?,'observed')''', (school, focus, year))
            continue
        identity, revision, old, adopted = current
        desired = POLICY_FOCUS.get(policy, old)
        results = db.execute('''SELECT count(*),avg(score) FROM school_exams
            WHERE school=? AND year>=?''', (school, year - 3)).fetchone()
        changed = desired != old
        review = results[0] >= 4 and results[1] < 55 and year - adopted >= 3
        if shortage or year - adopted < 2 or not (changed or review):
            continue
        if not adjust(db, town, 'paper', -1):
            continue
        db.execute('UPDATE school_curricula SET retired=? WHERE id=?', (year, identity))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dependency_versions'").fetchone():
            from mandate_sim.runtime import dependencies, scheduler
            dependencies.publish(db, 'curriculum', identity,
                                 scheduler.year_tick(year), 'school curriculum retired')
        version = db.execute('''INSERT INTO school_curricula(school,revision,focus,author,adopted,basis)
            VALUES(?,?,?,?,?,?)''', (school, revision + 1, desired, head, year,
                                     'council policy' if changed else 'exam review')).lastrowid
        db.execute('UPDATE schools SET curriculum=? WHERE id=?', (desired, school))
        record(db, year, 'curriculum_revision', head,
               f'School #{school} adopted curriculum #{version}')


def bind(db, person, school, year):
    """Bind.

    Parameters: db, person, school, year.
    """
    row = db.execute('''SELECT e.started FROM school_enrollment e
        WHERE e.person=? AND e.school=? AND e.departed IS NULL''', (person, school)).fetchone()
    if row is None:
        raise ValueError('No active enrollment')
    started = row[0]
    assigned = db.execute('''SELECT c.focus FROM pupil_curricula p JOIN school_curricula c ON c.id=p.curriculum
        WHERE p.person=? AND p.enrollment=?''', (person, started)).fetchone()
    if assigned:
        return assigned[0]
    current = db.execute('''SELECT
        id,
        focus
    FROM school_curricula WHERE school=? AND retired IS NULL''',
                         (school,)).fetchone()
    if current is None:
        raise ValueError('School has no current curriculum')
    db.execute('INSERT INTO pupil_curricula VALUES(?,?,?,?)', (person, started, current[0], year))
    return current[1]


def inspect(db, school):
    """Inspect.

    Parameters: db, school.
    """
    for version, revision, focus, author, adopted, retired, basis in db.execute('''SELECT
        id,
        revision,
        focus,
        author,
        adopted,
        retired,
        basis
    FROM school_curricula WHERE school=? ORDER BY revision DESC LIMIT 20''', (school,)):
        pupils = db.execute('''SELECT count(*) FROM pupil_curricula p JOIN school_enrollment e
            ON e.person=p.person AND e.started=p.enrollment WHERE p.curriculum=? AND e.departed IS NULL''',
                            (version,)).fetchone()[0]
        print(f'Curriculum #{version} | revision {revision} | {focus} | {adopted}'
              f' | {basis} | author {author} | {pupils} current pupils' +
              (f' | retired {retired}' if retired is not None else ''))
