"""Sparse hereditary spiritual marks and their individual awakening histories."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE bloodline_marks(
    person INTEGER NOT NULL REFERENCES people(id), mark TEXT NOT NULL,
    source INTEGER REFERENCES people(id), generation INTEGER NOT NULL CHECK(generation>=0),
    appeared INTEGER NOT NULL, awakened INTEGER, intensity INTEGER NOT NULL CHECK(intensity BETWEEN 1 AND 100),
    PRIMARY KEY(person,mark)
);
CREATE INDEX mark_inheritance ON bloodline_marks(source,mark);
CREATE INDEX unawakened_marks ON bloodline_marks(person,mark) WHERE awakened IS NULL;
CREATE TABLE bloodline_milestones(
    person INTEGER NOT NULL REFERENCES people(id), mark TEXT NOT NULL,
    year INTEGER NOT NULL, milestone TEXT NOT NULL,
    PRIMARY KEY(person,mark,milestone), FOREIGN KEY(person,mark) REFERENCES bloodline_marks(person,mark)
);
"""


@dataclass(frozen=True)
class Mark:
    """Mark data and behavior."""
    name: str
    qi: int
    affinity: int
    aptitude: int
    inheritance: int
    bonus: int


MARKS = (
    Mark('Verdant Pulse', 54, 2, 52, 40, 2),
    Mark('Tide Memory', 57, 3, 58, 37, 3),
    Mark('Ember Vein', 62, 4, 63, 35, 4),
    Mark('Storm Echo', 72, 6, 66, 28, 5),
    Mark('Star Meridian', 76, 8, 73, 25, 6),
)


def install(world):
    """Install.

    Parameters: world.
    """
    db = world.db
    seed = int(world.meta('seed')) % 80021
    for index, mark in enumerate(MARKS, 1):
        db.execute('''INSERT INTO bloodline_marks(person,mark,source,generation,appeared,awakened,intensity)
            SELECT p.id,?,NULL,0,?,NULL,30+(p.id*3191+?)%49 FROM people p
            WHERE p.death IS NULL AND p.aptitude>=?
              AND ((p.root=? AND (p.id*131071+?)%7001=?) OR
                   (p.bone=1 AND (p.id+?)%?=0))''',
                   (mark.name, world.year, seed, mark.aptitude, mark.affinity, seed, index, seed, len(MARKS)))


def inherit(world, year, first_child):
    """Inherit.

    Parameters: world, year, first_child.
    """
    db = world.db
    seed = int(world.meta('seed')) % 1000003
    for index, mark in enumerate(MARKS, 1):
        db.execute('''INSERT INTO bloodline_marks(person,mark,source,generation,appeared,intensity)
            WITH parents AS (
                SELECT c.id child,b.person,b.generation,b.intensity,
                    row_number() OVER (PARTITION BY c.id ORDER BY b.intensity DESC,b.person) preferred
                FROM people c JOIN bloodline_marks b ON b.person IN (c.mother,c.father)
                WHERE c.id>? AND b.mark=?
                  AND (c.id*65537+b.person*313+?*1049+?*79)%100 <
                      min(62,?+b.intensity/10+CASE WHEN b.awakened IS NOT NULL THEN 7 ELSE 0 END)
            )
            SELECT child,?,person,generation+1,?,
                max(18,min(99,intensity+((child*193+?*17)%19)-10))
            FROM parents WHERE preferred=1 ORDER BY child''',
                   (first_child, mark.name, year, seed, mark.inheritance, mark.name, year, seed))
        db.execute('''INSERT OR IGNORE INTO bloodline_marks(person,mark,source,generation,appeared,intensity)
            SELECT id,?,NULL,0,?,38+(id*131+?)%37 FROM people WHERE id>? AND aptitude>=?
                AND ((id*4781+?*937+?*13)%35797)=?''',
                   (mark.name, year, seed, first_child, mark.aptitude, year, seed, index))


def awaken(db, year):
    """Awaken.

    Parameters: db, year.
    """
    for mark in MARKS:
        awakened = db.execute('''UPDATE bloodline_marks AS b SET awakened=?
            FROM people p JOIN settlements s ON s.id=p.home
            WHERE b.person=p.id AND b.mark=? AND b.awakened IS NULL AND p.death IS NULL
            AND ?-p.birth>=12 AND s.qi+b.intensity/7>=? AND p.aptitude+b.intensity/6>=?
            AND ((p.id*7919+?*5449)%29=0 OR (p.root=? AND (p.id+?)%7=0))
            RETURNING person,mark''', (year, mark.name, year, mark.qi, mark.aptitude, year, mark.affinity, year)).fetchall()
        for pid, name in awakened:
            db.execute('INSERT INTO bloodline_milestones VALUES(?,?,?,\'awakened\')', (pid, name, year))
            record(db, year, 'bloodline_awakened', pid, f'Awakened the {name} bloodline')


def train(db, year, preset):
    """Train.

    Parameters: db, year, preset.
    """
    db.execute('CREATE TEMP TABLE IF NOT EXISTS bloodline_bonus(mark TEXT PRIMARY KEY,bonus INTEGER)')
    db.execute('DELETE FROM bloodline_bonus')
    db.executemany('INSERT INTO bloodline_bonus VALUES(?,?)', ((m.name, m.bonus) for m in MARKS))
    db.execute('''WITH bonuses AS MATERIALIZED (
        SELECT a.person,max(k.bonus+a.intensity/40) gain FROM bloodline_marks a
        JOIN people p ON p.id=a.person JOIN bloodline_bonus k ON k.mark=a.mark
        JOIN ordinary_practice pr ON pr.person=p.id AND pr.year=? AND pr.outcome='practiced'
        WHERE a.awakened IS NOT NULL AND p.death IS NULL AND p.realm<10 AND ?-p.birth>=14
          AND (p.root>0 OR p.physique>0)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
          AND (?<>'dawn' OR EXISTS (SELECT 1 FROM knowledge n WHERE n.person=p.id AND n.mastery>=15))
        GROUP BY a.person
    ) UPDATE people SET progress=progress+b.gain FROM bonuses b WHERE people.id=b.person''', (year, year, preset))


def deepen(db, year):
    """Deepen.

    Parameters: db, year.
    """
    milestones = db.execute('''INSERT OR IGNORE INTO bloodline_milestones
        SELECT b.person,b.mark,?,'refined' FROM bloodline_marks b
        JOIN people p ON p.id=b.person WHERE b.awakened IS NOT NULL AND p.death IS NULL
        AND p.realm>=2 AND p.aptitude>=65 AND b.intensity>=48
        RETURNING person,mark''', (year,)).fetchall()
    for pid, mark in milestones:
        db.execute('UPDATE bloodline_marks SET intensity=min(100,intensity+14) WHERE person=? AND mark=?',
                   (pid, mark))
        record(db, year, 'bloodline_refined', pid, f'Refined the {mark} bloodline')


def inspect_person(db, pid):
    """Inspect person.

    Parameters: db, pid.
    """
    for mark, source, generation, appeared, awakened, intensity in db.execute('''SELECT
        mark,
        source,
        generation,
        appeared,
        awakened,
        intensity
    FROM bloodline_marks WHERE person=? ORDER BY mark''', (pid,)):
        print(f'{mark} | generation {generation} | intensity {intensity} | recorded {appeared}' +
              (f' | inherited from #{source}' if source else '') +
              (f' | awakened {awakened}' if awakened is not None else ' | dormant'))


def catalog(db):
    """Catalog.

    Parameters: db.
    """
    for name, total, living, awakened in db.execute('''SELECT b.mark,count(*),sum(p.death IS NULL),
            sum(b.awakened IS NOT NULL AND p.death IS NULL) FROM bloodline_marks b
        JOIN people p ON p.id=b.person GROUP BY b.mark ORDER BY b.mark'''):
        print(f'{name} | {total:,} recorded carriers | {living:,} living | {awakened:,} awakened')


def trace(db, pid, mark):
    """Trace.

    Parameters: db, pid, mark.
    """
    lines = db.execute('''WITH RECURSIVE lineage(person,source,depth) AS (
        SELECT person,source,0 FROM bloodline_marks WHERE person=? AND mark=?
        UNION ALL
        SELECT b.person,b.source,l.depth+1 FROM lineage l JOIN bloodline_marks b
            ON b.person=l.source AND b.mark=? WHERE l.depth<60
    ) SELECT p.id,p.name,l.depth,b.intensity,b.awakened FROM lineage l JOIN people p ON p.id=l.person
        JOIN bloodline_marks b ON b.person=l.person AND b.mark=? ORDER BY l.depth''', (pid, mark, mark, mark)).fetchall()
    if not lines:
        print('No matching bloodline for that person.')
    for identity, name, depth, intensity, awakened in lines:
        print(f'{depth}: #{identity} {name} | intensity {intensity}' +
              (f' | awakened year {awakened}' if awakened is not None else ' | dormant'))
