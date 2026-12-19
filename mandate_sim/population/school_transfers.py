"""Preserve coursework for pupils displaced by relocation or school closure."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE school_transfers(
    person INTEGER NOT NULL, prior_started INTEGER NOT NULL,
    requested INTEGER NOT NULL, expires INTEGER NOT NULL,
    remaining INTEGER NOT NULL CHECK(remaining>0),
    destination INTEGER REFERENCES schools(id), resumed INTEGER,
    credit INTEGER CHECK(credit>=0), closed INTEGER,
    outcome TEXT CHECK(outcome IN ('admitted','expired','deceased','completed')),
    PRIMARY KEY(person,prior_started),
    FOREIGN KEY(person,prior_started) REFERENCES school_enrollment(person,started),
    FOREIGN KEY(person,resumed) REFERENCES school_enrollment(person,started),
    CHECK(expires>=requested),
    CHECK((closed IS NULL)=(outcome IS NULL)),
    CHECK((outcome IS 'admitted')=(resumed IS NOT NULL)),
    CHECK((resumed IS NULL)=(destination IS NULL)),
    CHECK((resumed IS NULL)=(credit IS NULL))
);
CREATE UNIQUE INDEX current_school_transfer ON school_transfers(person) WHERE closed IS NULL;
CREATE INDEX school_transfer_queue ON school_transfers(requested,person) WHERE closed IS NULL;
"""


def queue_departures(db, year, departures):
    """Queue departures.

    Parameters: db, year, departures.
    """
    for pid, school, started, due in departures:
        alive = db.execute('SELECT death IS NULL FROM people WHERE id=?', (pid,)).fetchone()
        if not alive or not alive[0]:
            continue
        remaining = min(3, max(1, due - year + 1))
        changed = db.execute('''INSERT INTO school_transfers(person,prior_started,requested,expires,remaining)
            VALUES(?,?,?,?,?) ON CONFLICT(person,prior_started) DO NOTHING''',
                             (pid, started, year, year + 4, remaining)).rowcount
        if changed:
            record(db, year, 'school_transfer_requested', pid,
                   f'Coursework from school #{school} is awaiting transfer')


def close_ineligible(db, year):
    """Close ineligible.

    Parameters: db, year.
    """
    db.execute('''UPDATE school_transfers SET closed=?,outcome=CASE
        WHEN EXISTS(SELECT 1 FROM people p WHERE p.id=school_transfers.person AND p.death IS NOT NULL)
            THEN 'deceased'
        WHEN EXISTS(SELECT 1 FROM academic_profiles p WHERE p.person=school_transfers.person)
            THEN 'completed'
        ELSE 'expired' END
        WHERE closed IS NULL AND (expires<? OR
            EXISTS(SELECT 1 FROM people p WHERE p.id=school_transfers.person AND p.death IS NOT NULL) OR
            EXISTS(SELECT 1 FROM academic_profiles p WHERE p.person=school_transfers.person))''', (year, year))


def candidates(db, year):
    """Candidates.

    Parameters: db, year.
    """
    return db.execute('''SELECT q.person,q.prior_started,q.remaining,e.learning,coalesce(v.focus,old.curriculum),
        dest.id,dest.curriculum,s.population,coalesce(f.condition,0)
        FROM school_transfers q JOIN school_enrollment e
          ON e.person=q.person AND e.started=q.prior_started
        LEFT JOIN pupil_curricula pc ON pc.person=e.person AND pc.enrollment=e.started
        LEFT JOIN school_curricula v ON v.id=pc.curriculum
        JOIN schools old ON old.id=e.school JOIN people p ON p.id=q.person
        JOIN schools dest ON dest.settlement=p.home AND dest.closed IS NULL
        JOIN settlements s ON s.id=p.home
        LEFT JOIN civic_facilities f ON f.settlement=s.id AND f.building='Trade School' AND f.closed IS NULL
        WHERE q.closed IS NULL AND s.shortage=0 AND p.death IS NULL
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM school_enrollment n WHERE n.person=p.id
              AND (n.departed IS NULL OR n.started=?))
        ORDER BY dest.id,q.requested,e.learning DESC,q.person''', (year,)).fetchall()


def resume(db, year, pid, prior, remaining, learning, old_focus, school, focus):
    """Resume.

    Parameters: db, year, pid, prior, remaining, learning, old_focus, school, focus.
    """
    credit = learning if old_focus == focus else learning * 3 // 4
    db.execute('''INSERT INTO school_enrollment(person,school,started,finish,learning)
        VALUES(?,?,?,?,?)''', (pid, school, year, year + remaining, credit))
    db.execute('''UPDATE school_transfers SET destination=?,resumed=?,credit=?,closed=?,outcome='admitted'
        WHERE person=? AND prior_started=?''', (school, year, credit, year, pid, prior))
    record(db, year, 'school_transfer_admitted', pid,
           f'Resumed study at school #{school} with {credit} credits carried forward')


def step(db, year, capacity):
    """Step.

    Parameters: db, year, capacity.
    """
    close_ineligible(db, year)
    remaining_places = {}
    for pid, prior, remaining, learning, old_focus, school, focus, population, facility in candidates(db, year):
        if school not in remaining_places:
            enrolled = db.execute('SELECT count(*) FROM school_enrollment WHERE school=? AND departed IS NULL',
                                  (school,)).fetchone()[0]
            remaining_places[school] = capacity(population, facility) - enrolled
        if remaining_places[school] > 0:
            resume(db, year, pid, prior, remaining, learning, old_focus, school, focus)
            remaining_places[school] -= 1


def inspect(db, pid):
    """Inspect.

    Parameters: db, pid.
    """
    for year, expires, source, learning, destination, resumed, credit, outcome in db.execute('''SELECT
        q.requested,
        q.expires,
        e.school,
        e.learning,
        q.destination,
        q.resumed,
        q.credit,
        q.outcome
    FROM school_transfers q JOIN school_enrollment e ON e.person=q.person AND e.started=q.prior_started
        WHERE q.person=? ORDER BY q.requested DESC,q.prior_started DESC LIMIT 20''', (pid,)):
        if destination is not None:
            status = f'resumed in {resumed} at school #{destination} with {credit} credits'
        else:
            status = outcome or f'awaiting a place through {expires}'
        print(f'Year {year} | school #{source}, {learning} previous credits | {status}')
