"""Configurable spiritual body plans and connected-channel coordination."""
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE spiritual_anatomies(
    person INTEGER PRIMARY KEY REFERENCES people(id), plan TEXT NOT NULL,
    recorded INTEGER NOT NULL, constitution INTEGER NOT NULL CHECK(constitution BETWEEN 0 AND 100)
);
CREATE TABLE anatomy_links(
    person INTEGER NOT NULL REFERENCES spiritual_anatomies(person),
    first TEXT NOT NULL, second TEXT NOT NULL, formed INTEGER NOT NULL,
    PRIMARY KEY(person,first,second), CHECK(first<second),
    FOREIGN KEY(person,first) REFERENCES qi_channels(person,channel),
    FOREIGN KEY(person,second) REFERENCES qi_channels(person,channel)
);
CREATE TABLE anatomy_coordination(
    person INTEGER NOT NULL REFERENCES spiritual_anatomies(person), year INTEGER NOT NULL,
    links INTEGER NOT NULL CHECK(links>0), gain INTEGER NOT NULL CHECK(gain BETWEEN 0 AND 3),
    PRIMARY KEY(person,year)
);
"""


@dataclass(frozen=True)
class Plan:
    """Plan data and behavior."""
    name: str
    favored: tuple
    bonus: int


PLANS = (
    Plan('rooted', ('Root Gate', 'Jade Spine'), 3),
    Plan('circulatory', ('Breath Circuit', 'Jade Spine'), 3),
    Plan('transcendent', ('Jade Spine', 'Celestial Bridge'), 4),
    Plan('balanced', (), 1),
)
CATALOG = {p.name: p for p in PLANS}


def establish(db, year):
    """Establish.

    Parameters: db, year.
    """
    for person, root, bone, physique, aptitude in db.execute("""SELECT DISTINCT p.id,p.root,p.bone,p.physique,p.aptitude
        FROM people p JOIN qi_channels q ON q.person=p.id LEFT JOIN spiritual_anatomies a ON a.person=p.id
        WHERE a.person IS NULL ORDER BY p.id""").fetchall():
        plan = 'transcendent' if physique else 'rooted' if root in (1, 2, 5) else (
            'circulatory' if root in (3, 4, 8) else 'balanced')
        constitution = min(100, 20 + aptitude // 3 + bone * 7 + physique * 10)
        db.execute('INSERT INTO spiritual_anatomies VALUES(?,?,?,?)',
                   (person, plan, year, constitution))
    for person, plan in db.execute('''SELECT DISTINCT a.person,a.plan FROM spiritual_anatomies a
        JOIN qi_channels q ON q.person=a.person JOIN people p ON p.id=a.person
        WHERE p.death IS NULL AND (a.recorded=? OR q.opened=?) ORDER BY a.person''', (year, year)).fetchall():
        names = [name for (name,) in db.execute(
            'SELECT channel FROM qi_channels WHERE person=? ORDER BY channel', (person,))]
        favored = CATALOG[plan].favored
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                if favored and first not in favored and second not in favored:
                    continue
                db.execute('INSERT OR IGNORE INTO anatomy_links VALUES(?,?,?,?)',
                           (person, first, second, year))


def capacity(db, person, channel):
    """Capacity.

    Parameters: db, person, channel.
    """
    row = db.execute('SELECT plan FROM spiritual_anatomies WHERE person=?', (person,)).fetchone()
    if not row:
        return 0
    plan = CATALOG[row[0]]
    return plan.bonus if channel in plan.favored else 0


def coordinate(db, year, preset):
    """Coordinate.

    Parameters: db, year, preset.
    """
    rows = db.execute("""SELECT a.person,count(*) FROM anatomy_links a
        JOIN qi_channels x ON x.person=a.person AND x.channel=a.first
        JOIN qi_channels y ON y.person=a.person AND y.channel=a.second
        JOIN people p ON p.id=a.person WHERE p.death IS NULL AND p.realm BETWEEN 1 AND 3
          AND EXISTS(SELECT 1 FROM ordinary_practice pr WHERE pr.person=p.id
                     AND pr.year=? AND pr.outcome='practiced')
          AND x.injury<20 AND y.injury<20
          AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
          AND (?<>'dawn' OR EXISTS(SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.mastery>=15))
        GROUP BY a.person ORDER BY a.person""", (year, preset)).fetchall()
    for person, links in rows:
        gain = min(3, links)
        db.execute('INSERT INTO anatomy_coordination VALUES(?,?,?,?)', (person, year, links, gain))
        db.execute('UPDATE people SET progress=progress+? WHERE id=?', (gain, person))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    row = db.execute(
        'SELECT plan,recorded,constitution FROM spiritual_anatomies WHERE person=?', (person,)).fetchone()
    if not row:
        print('No spiritual anatomy recorded.')
        return
    print(f'{row[0]} plan | recorded {row[1]} | constitution {row[2]}')
    for first, second, year in db.execute('SELECT first,second,formed FROM anatomy_links WHERE person=? ORDER BY formed,first,second', (person,)):
        print(f'  {first} / {second} | linked {year}')
    rows = db.execute('SELECT year,links,gain FROM anatomy_coordination WHERE person=? ORDER BY year DESC LIMIT 16 OFFSET ?',
                      (person, (page - 1) * 15)).fetchall()
    for year, links, gain in rows[:15]:
        print(f'  {year} | {links} coordinated links | progress +{gain}')
    if len(rows) > 15:
        print(f'More records on page {page+1}.')
