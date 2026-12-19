"""Courtesy names and titles registered against documented life events."""

from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE personal_names(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    name TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('courtesy','title')),
    granted INTEGER NOT NULL, source INTEGER NOT NULL REFERENCES events(id),
    registrar INTEGER NOT NULL REFERENCES people(id), retired INTEGER,
    UNIQUE(person,kind,source), CHECK(person<>registrar), CHECK(retired IS NULL OR retired>=granted)
);
CREATE INDEX name_lookup ON personal_names(person,retired,name);
CREATE INDEX name_text_lookup ON personal_names(name,person);
"""

SYLLABLES = ('Tian', 'Yun', 'Qing', 'Ming', 'Lan', 'Jing',
             'Shen', 'Yue', 'Hao', 'Lin', 'An', 'Feng')
TITLES = {'council_election': 'Councilor', 'school_distinction': 'Distinguished Scholar',
          'foundation_design_published': 'Foundation Scholar', 'technique_invented': 'Method Scholar'}


def step(db, year, seed):
    """Step.

    Parameters: db, year, seed.
    """
    kinds = tuple(TITLES)
    rows = db.execute(f"""SELECT e.id,e.person,e.kind,p.home,c.leader FROM events e
        JOIN people p ON p.id=e.person JOIN councils c ON c.settlement=p.home
        JOIN people w ON w.id=c.leader WHERE e.year=? AND e.kind IN ({','.join('?' for _ in kinds)})
          AND p.death IS NULL AND w.death IS NULL AND w.home=p.home AND w.id<>p.id
        ORDER BY e.id""", (year, *kinds)).fetchall()
    for source, person, kind, town, witness in rows:
        if db.execute('SELECT 1 FROM personal_names WHERE person=? AND source=?', (person, source)).fetchone():
            continue
        if not db.execute("SELECT 1 FROM personal_names WHERE person=? AND kind='courtesy'", (person,)).fetchone():
            rng = rng_for(seed, 'courtesy-name', person, source)
            first, second = rng.sample(SYLLABLES, 2)
            db.execute("""INSERT INTO personal_names(person,name,kind,granted,source,registrar)
                VALUES(?,?,'courtesy',?,?,?)""", (person, first + '-' + second, year, source, witness))
        title = TITLES[kind]
        if not db.execute("""SELECT 1 FROM personal_names WHERE person=? AND kind='title'
            AND name=? AND retired IS NULL""", (person, title)).fetchone():
            db.execute("""INSERT INTO personal_names(person,name,kind,granted,source,registrar)
                VALUES(?,?,'title',?,?,?)""", (person, title, year, source, witness))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for name, kind, year, source, registrar, retired in db.execute("""SELECT
        name,
        kind,
        granted,
        source,
        registrar,
        retired
    FROM personal_names WHERE person=? ORDER BY granted DESC,id DESC LIMIT 15 OFFSET ?""",
                                                                   (person, (page - 1) * 15)):
        print(f'{kind}: {name} | granted {year} | event #{source} | registrar #{registrar}' +
              (f' | retired {retired}' if retired is not None else ''))
