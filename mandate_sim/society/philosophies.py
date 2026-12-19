"""Local schools of thought, mentorship, and evolving personal convictions."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for, traits


SCHEMA = """
CREATE TABLE philosophies(
    id INTEGER PRIMARY KEY, home INTEGER NOT NULL REFERENCES settlements(id),
    founder INTEGER NOT NULL REFERENCES people(id), doctrine TEXT NOT NULL, name TEXT NOT NULL,
    founded INTEGER NOT NULL, retired INTEGER
);
CREATE UNIQUE INDEX local_doctrines ON philosophies(home,doctrine) WHERE retired IS NULL;
CREATE TABLE adherents(
    person INTEGER NOT NULL REFERENCES people(id), philosophy INTEGER NOT NULL REFERENCES philosophies(id),
    mentor INTEGER REFERENCES people(id), adopted INTEGER NOT NULL, left INTEGER,
    conviction INTEGER NOT NULL CHECK(conviction BETWEEN 0 AND 100),
    PRIMARY KEY(person,adopted)
);
CREATE UNIQUE INDEX active_adherence ON adherents(person) WHERE left IS NULL;
CREATE INDEX philosophy_adherents ON adherents(philosophy,person) WHERE left IS NULL;
CREATE TABLE philosophy_dialogues(
    id INTEGER PRIMARY KEY, philosophy INTEGER NOT NULL REFERENCES philosophies(id),
    host INTEGER NOT NULL REFERENCES people(id), home INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, audience INTEGER NOT NULL, mood INTEGER NOT NULL
);
CREATE TABLE philosophy_listeners(
    dialogue INTEGER NOT NULL REFERENCES philosophy_dialogues(id),
    person INTEGER NOT NULL REFERENCES people(id), response INTEGER NOT NULL,
    PRIMARY KEY(dialogue,person)
);
"""


@dataclass(frozen=True)
class Doctrine:
    """Doctrine data and behavior."""
    key: str
    title: str
    preference: str
    counterpart: str
    action: str


DOCTRINES = (
    Doctrine('continuity', 'Quiet Hearth', 'family_devotion', 'loyalty', 'cooperate'),
    Doctrine('inquiry', 'Open Tablet', 'curiosity', 'patience', 'make_agreement'),
    Doctrine('discipline', 'Still Water', 'discipline', 'honor', 'reconcile'),
    Doctrine('stewardship', 'Common Garden', 'kindness', 'empathy', 'cooperate'),
)

CATALOG = {doctrine.key: doctrine for doctrine in DOCTRINES}


def favor(doctrine, personality):
    """Favor.

    Parameters: doctrine, personality.
    """
    return (2 * personality[doctrine.preference] + personality[doctrine.counterpart]) // 3


def found(world, year):
    """Found.

    Parameters: world, year.
    """
    db = world.db
    if year < 6:
        return
    seed = int(world.meta('seed'))
    for home, name in db.execute('''SELECT
        s.id,
        s.name
    FROM settlements s
        WHERE s.population>=78 AND s.shortage=0 AND (s.id+?)%6=0
            AND (SELECT count(*) FROM philosophies doctrine WHERE doctrine.home=s.id AND doctrine.retired IS NULL)<2
        ORDER BY s.id''', (year,)).fetchall():
        people = db.execute('''SELECT p.id,p.ambition,p.loyalty,p.comprehension,
                coalesce(a.literacy,0) FROM people p LEFT JOIN academic_profiles a ON a.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 26 AND 67
              AND p.comprehension>=78 AND NOT EXISTS (SELECT 1 FROM adherents m
                  WHERE m.person=p.id AND m.left IS NULL)
            ORDER BY p.comprehension+coalesce(a.literacy,0) DESC,p.id LIMIT 7''', (home, year)).fetchall()
        held = {key for (key,) in db.execute(
            'SELECT doctrine FROM philosophies WHERE home=? AND retired IS NULL', (home,))}
        if not people:
            continue
        strongest = []
        for pid, ambition, loyalty, comprehension, literacy in people:
            personality = traits(seed, pid, ambition, loyalty)
            for doctrine in DOCTRINES:
                if doctrine.key not in held:
                    score = favor(doctrine, personality) + literacy // 14 + comprehension // 13
                    strongest.append((score, pid, doctrine))
        quality, pid, doctrine = max(strongest, key=lambda row: (row[0], -row[1]))
        if quality < 78:
            continue
        title = f'{doctrine.title} of {name.split(" (",1)[0]}'
        identity = db.execute('''INSERT INTO philosophies(home,founder,doctrine,name,founded)
            VALUES(?,?,?,?,?)''', (home, pid, doctrine.key, title, year)).lastrowid
        db.execute('INSERT INTO adherents VALUES(?,?,NULL,?,NULL,?)',
                   (pid, identity, year, min(92, quality)))
        record(db, year, 'philosophy_founded', pid, f'Founded philosophy #{identity}, {title}')


def public_dialogues(world, year):
    """Public dialogues.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    candidates = db.execute('''SELECT
        f.id,
        f.home,
        f.doctrine,
        k.cohesion
    FROM philosophies f
        JOIN settlement_cohesion k ON k.settlement=f.home JOIN settlements s ON s.id=f.home
        WHERE f.retired IS NULL AND s.shortage=0 AND (f.id+?)%4=0 ORDER BY f.id''', (year,)).fetchall()
    for identity, home, key, cohesion in candidates:
        speaker = db.execute('''SELECT
            a.person,
            a.conviction
        FROM adherents a JOIN people p ON p.id=a.person
            WHERE a.philosophy=? AND a.left IS NULL AND p.death IS NULL AND p.home=?
              AND ?-p.birth>=20 AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
            ORDER BY a.conviction DESC,p.comprehension DESC,p.id LIMIT 1''', (identity, home, year)).fetchone()
        if speaker is None:
            continue
        listeners = db.execute('''SELECT
            p.id,
            p.ambition,
            p.loyalty,
            a.philosophy,
            a.conviction,
            a.adopted
        FROM people p LEFT JOIN adherents a ON a.person=p.id AND a.left IS NULL
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=14 AND p.id<>?
              AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
            ORDER BY (p.id*8731+?)%100003,p.id LIMIT 18''', (home, year, speaker[0], year * 9973 + seed % 100003)).fetchall()
        if not listeners:
            continue
        dialogue = db.execute('''INSERT INTO philosophy_dialogues(philosophy,host,home,year,audience,mood)
            VALUES(?,?,?,?,?,?)''', (identity, speaker[0], home, year, len(listeners), cohesion)).lastrowid
        doctrine = CATALOG[key]
        for pid, ambition, loyalty, old, conviction, adopted in listeners:
            rng = rng_for(seed, 'philosophy-dialogue', dialogue, pid)
            personality = traits(seed, pid, ambition, loyalty)
            response = max(0, min(100, favor(doctrine, personality) + cohesion //
                           8 + speaker[1] // 13 + rng.randint(-9, 9)))
            db.execute('INSERT INTO philosophy_listeners VALUES(?,?,?)', (dialogue, pid, response))
            if old == identity:
                db.execute('UPDATE adherents SET conviction=min(100,conviction+?) WHERE person=? AND left IS NULL',
                           (2 + response // 20, pid))
            elif response >= 76 and (old is None or adopted < year and response >= conviction + 14):
                db.execute('UPDATE adherents SET left=? WHERE person=? AND left IS NULL', (year, pid))
                db.execute('INSERT INTO adherents VALUES(?,?,?,?,NULL,?)',
                           (pid, identity, speaker[0], year, response))
                record(db, year, 'philosophy_adopted', pid,
                       f'Adopted philosophy #{identity} after dialogue #{dialogue}')
        record(db, year, 'philosophy_dialogue',
               speaker[0], f'Hosted dialogue #{dialogue} for philosophy #{identity}')


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    db.execute('''UPDATE adherents SET left=? WHERE left IS NULL AND EXISTS (
        SELECT 1 FROM people p WHERE p.id=adherents.person AND p.death IS NOT NULL)''', (year,))
    db.execute('''UPDATE philosophies SET retired=? WHERE retired IS NULL AND NOT EXISTS (
        SELECT 1 FROM adherents a WHERE a.philosophy=philosophies.id AND a.left IS NULL)''', (year,))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    maintain(world.db, year)
    found(world, year)
    public_dialogues(world, year)


def affinities(db, first, second):
    """Affinities.

    Parameters: db, first, second.
    """
    current = db.execute('''SELECT
        a.person,
        a.philosophy,
        d.doctrine,
        a.conviction
    FROM adherents a
        JOIN philosophies d ON d.id=a.philosophy WHERE a.person IN (?,?) AND a.left IS NULL''',
                         (first, second)).fetchall()
    if len(current) != 2 or current[0][1] != current[1][1]:
        return None, 0
    return CATALOG[current[0][2]].action, min(current[0][3], current[1][3]) // 24


def inspect(db, home=None):
    """Inspect.

    Parameters: db, home.
    """
    for identity, name, place, pid, year, retired, size in db.execute('''SELECT f.id,f.name,f.home,f.founder,
        f.founded,f.retired,(SELECT count(*) FROM adherents a WHERE a.philosophy=f.id AND a.left IS NULL)
        FROM philosophies f WHERE (? IS NULL OR f.home=?) ORDER BY f.founded DESC,f.id DESC LIMIT 45''',
                                                                      (home, home)):
        print(f'Philosophy #{identity} {name} | settlement #{place} | founder #{pid} | began {year} | {size} adherents' +
              (f' | ended {retired}' if retired is not None else ''))


def person(db, pid):
    """Person.

    Parameters: db, pid.
    """
    row = db.execute('''SELECT
        f.name,
        a.adopted,
        a.conviction,
        a.mentor
    FROM adherents a
        JOIN philosophies f ON f.id=a.philosophy WHERE a.person=? AND a.left IS NULL''', (pid,)).fetchone()
    if row:
        name, year, strength, mentor = row
        print(f'Conviction | {name} since {year} | {strength}/100' +
              (f' | mentor #{mentor}' if mentor else ''))
