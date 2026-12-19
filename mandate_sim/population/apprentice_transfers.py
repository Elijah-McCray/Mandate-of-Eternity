"""Continuity for vocational apprentices who lose their instructors."""

from mandate_sim.world.civilization import record
from mandate_sim.economy import labor_capacity


SCHEMA = """
CREATE TABLE apprentice_transfers(
    id INTEGER PRIMARY KEY, student INTEGER NOT NULL REFERENCES apprenticeships(student),
    previous INTEGER NOT NULL REFERENCES people(id), requested INTEGER NOT NULL,
    remaining INTEGER NOT NULL CHECK(remaining>0), expires INTEGER NOT NULL,
    successor INTEGER REFERENCES people(id), settled INTEGER,
    outcome TEXT CHECK(outcome IN ('transferred','resumed','expired','deceased')),
    CHECK(expires>=requested), CHECK((settled IS NULL)=(outcome IS NULL)),
    CHECK((outcome IS 'transferred' OR outcome IS 'resumed')=(successor IS NOT NULL))
);
CREATE UNIQUE INDEX active_apprentice_transfer ON apprentice_transfers(student) WHERE settled IS NULL;
CREATE INDEX apprentice_transfer_history ON apprentice_transfers(student,requested DESC);
"""


def request(db, year):
    """Request.

    Parameters: db, year.
    """
    entered = db.execute('''INSERT INTO apprentice_transfers(student,previous,requested,remaining,expires)
        SELECT a.student,a.mentor,?,max(1,a.due-?),?+3
        FROM apprenticeships a JOIN people p ON p.id=a.student JOIN people m ON m.id=a.mentor
        WHERE a.ended IS NULL AND p.death IS NULL AND (m.death IS NOT NULL OR p.home<>m.home)
          AND NOT EXISTS (SELECT 1 FROM apprentice_transfers t
              WHERE t.student=a.student AND t.settled IS NULL)
        ORDER BY a.student RETURNING id,student,previous''', (year, year, year)).fetchall()
    for identity, student, mentor in entered:
        record(db, year, 'apprentice_transfer_requested', student,
               f'Apprentice transfer #{identity} requested after losing mentor #{mentor}')


def mentor_for(db, year, student, previous, home, profession):
    """Mentor for.

    Parameters: db, year, student, previous, home, profession.
    """
    candidates = db.execute('''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND p.id<>? AND ?-p.birth BETWEEN 24 AND 68
          AND f.profession=? AND (f.qualified OR p.id=? OR p.comprehension>=65)
          AND (SELECT count(*) FROM apprenticeships a WHERE a.mentor=p.id AND a.ended IS NULL
                AND a.student<>?)<2
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY (p.id=?) DESC,f.qualified DESC,p.comprehension DESC,p.id''',
                            (home, student, year, profession, previous, student, previous)).fetchall()
    available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                             'apprenticeship teaching', 6)
    if not available:
        return None
    mentor = available[0]
    return (mentor,)


def close(db, year, identity, student, outcome, mentor=None):
    """Close.

    Parameters: db, year, identity, student, outcome, mentor.
    """
    db.execute('UPDATE apprentice_transfers SET settled=?,outcome=?,successor=? WHERE id=?',
               (year, outcome, mentor, identity))
    detail = f' with person #{mentor}' if mentor is not None else ''
    record(db, year, 'apprentice_transfer_' + outcome, student,
           f'Apprentice transfer #{identity} {outcome}{detail}')


def assign(db, year):
    """Assign.

    Parameters: db, year.
    """
    pending = db.execute('''SELECT
        t.id,
        t.student,
        t.previous,
        t.remaining,
        t.expires,
        a.profession,
        p.home,
        p.death,
        s.shortage
    FROM apprentice_transfers t
        JOIN apprenticeships a ON a.student=t.student JOIN people p ON p.id=t.student
        LEFT JOIN settlements s ON s.id=p.home
        WHERE t.settled IS NULL ORDER BY t.requested,t.id''').fetchall()
    for identity, student, previous, remaining, expires, profession, home, death, shortage in pending:
        if death is not None:
            close(db, year, identity, student, 'deceased')
        elif year > expires:
            close(db, year, identity, student, 'expired')
        elif home is not None and shortage == 0:
            replacement = mentor_for(db, year, student, previous, home, profession)
            if replacement is not None:
                mentor = replacement[0]
                db.execute('UPDATE apprenticeships SET mentor=?,settlement=?,due=? WHERE student=?',
                           (mentor, home, year + remaining, student))
                labor_capacity.record_service(db, year, mentor, 'apprenticeship teaching',
                                              'apprentice transfer', identity)
                close(db, year, identity, student, 'resumed' if mentor ==
                      previous else 'transferred', mentor)


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    request(db, year)
    assign(db, year)


def inspect(db, person):
    """Inspect.

    Parameters: db, person.
    """
    for requested, previous, remaining, expires, successor, settled, outcome in db.execute('''SELECT
        requested,
        previous,
        remaining,
        expires,
        successor,
        settled,
        outcome
    FROM apprentice_transfers
        WHERE student=? ORDER BY requested DESC,id DESC LIMIT 20''', (person,)):
        status = f'{outcome} in {settled}' if outcome else f'waiting through {expires}'
        detail = f' | mentor #{successor}' if successor is not None else ''
        print(
            f'Year {requested} | former mentor #{previous} | {remaining} years remaining | {status}{detail}')
