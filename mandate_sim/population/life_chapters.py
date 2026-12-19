"""Dated personal life chapters and selective recollection for long-lived people."""
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get

SCHEMA = """
CREATE TABLE life_chapters(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    began INTEGER NOT NULL, ended INTEGER NOT NULL, source_event INTEGER NOT NULL REFERENCES events(id),
    theme TEXT NOT NULL, clarity INTEGER NOT NULL CHECK(clarity BETWEEN 1 AND 100),
    UNIQUE(person,source_event), CHECK(ended>=began)
);
CREATE TABLE life_recollections(
    chapter INTEGER NOT NULL REFERENCES life_chapters(id), year INTEGER NOT NULL,
    clarity INTEGER NOT NULL CHECK(clarity BETWEEN 1 AND 100),
    continuity_gain INTEGER NOT NULL CHECK(continuity_gain>=0), PRIMARY KEY(chapter,year)
);
CREATE INDEX life_chapter_history ON life_chapters(person,ended DESC);
"""


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    people = db.execute("""SELECT p.id,p.birth,p.realm,coalesce(a.continuity,100),coalesce(a.stress,0)
        FROM people p LEFT JOIN assimilation a ON a.person=p.id
        WHERE p.death IS NULL AND p.realm>=2 AND ?-p.birth>=40 AND (p.id+?)%5=0 ORDER BY p.id""",
                        (year, year)).fetchall()
    for person, birth, realm, continuity, stress in people:
        last = db.execute('SELECT max(ended) FROM life_chapters WHERE person=?',
                          (person,)).fetchone()[0]
        start = last + 1 if last is not None else birth
        if year - start >= 20:
            event = db.execute("""SELECT
                id,
                kind
            FROM events WHERE person=? AND year BETWEEN ? AND ?
                AND kind IN ('breakthrough','technique_invented','dao_insight','past_life_recalled',
                  'memorial_recorded','foundation_established','spirit_companion','identity_shift')
                AND NOT EXISTS(SELECT 1 FROM life_chapters c WHERE c.person=? AND c.source_event=events.id)
                ORDER BY year DESC,id DESC LIMIT 1""", (person, start, year, person)).fetchone()
            if event:
                db.execute('''INSERT INTO life_chapters(person,began,ended,source_event,theme,clarity)
                    VALUES(?,?,?,?,?,?)''', (person, start, year, event[0], event[1], min(95, 40 + realm * 8)))
        if not get(db, 'dao-assimilation') or continuity >= 75 and stress < 45:
            continue
        chapter = db.execute("""SELECT
            c.id,
            c.clarity
        FROM life_chapters c WHERE c.person=?
            AND NOT EXISTS(SELECT 1 FROM life_recollections r WHERE r.chapter=c.id AND r.year>=?)
            ORDER BY c.ended DESC,c.id DESC LIMIT 1""", (person, year - 10)).fetchone()
        if not chapter:
            continue
        identity, clarity = chapter
        gain = min(3, 1 + clarity // 35)
        db.execute('INSERT INTO life_recollections VALUES(?,?,?,?)',
                   (identity, year, clarity, gain))
        db.execute('''UPDATE assimilation SET continuity=min(100,continuity+?),stress=max(0,stress-2)
            WHERE person=?''', (gain, person))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        id,
        began,
        ended,
        theme,
        source_event,
        clarity
    FROM life_chapters WHERE person=?
        ORDER BY ended DESC,id DESC LIMIT 16 OFFSET ?""", (person, (page - 1) * 15)).fetchall()
    for identity, began, ended, theme, event, clarity in rows[:15]:
        print(f'Chapter #{identity} | {began}-{ended} | {theme} | event #{event} | clarity {clarity}')
        for year, amount in db.execute('SELECT year,continuity_gain FROM life_recollections WHERE chapter=? ORDER BY year DESC LIMIT 5', (identity,)):
            print(f'  Recalled {year} | continuity +{amount}')
    if len(rows) > 15:
        print(f'More chapters on page {page+1}.')
