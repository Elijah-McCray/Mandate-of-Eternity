"""Bounded inner ecosystems maintained by advanced cultivators."""
from mandate_sim.cultivation import energy
SCHEMA = """
CREATE TABLE inner_worlds(
    person INTEGER PRIMARY KEY REFERENCES people(id), founded INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0), reserve INTEGER NOT NULL CHECK(reserve>=0),
    ecology INTEGER NOT NULL CHECK(ecology BETWEEN 0 AND 100),
    stability INTEGER NOT NULL CHECK(stability BETWEEN 0 AND 100),
    CHECK(reserve<=capacity)
);
CREATE TABLE inner_world_years(
    person INTEGER NOT NULL REFERENCES inner_worlds(person), year INTEGER NOT NULL,
    opening INTEGER NOT NULL CHECK(opening>=0), channel TEXT, transferred INTEGER NOT NULL CHECK(transferred>=0),
    upkeep INTEGER NOT NULL CHECK(upkeep>=0), practice INTEGER NOT NULL CHECK(practice>=0),
    closing INTEGER NOT NULL CHECK(closing>=0), ecology INTEGER NOT NULL CHECK(ecology BETWEEN 0 AND 100),
    stability INTEGER NOT NULL CHECK(stability BETWEEN 0 AND 100), PRIMARY KEY(person,year),
    CHECK(opening+transferred=upkeep+practice+closing),
    FOREIGN KEY(person,channel) REFERENCES qi_channels(person,channel)
);
"""


def step(db, year, preset):
    """Step.

    Parameters: db, year, preset.
    """
    founders = db.execute("""SELECT
        p.id,
        f.capacity,
        f.integrity,
        d.depth
    FROM people p
        JOIN foundation_structures f ON f.person=p.id JOIN dao_domains d ON d.person=p.id
        WHERE p.death IS NULL AND p.realm>=3 AND f.integrity>=65 AND d.depth>=2
          AND NOT EXISTS(SELECT 1 FROM inner_worlds w WHERE w.person=p.id) ORDER BY p.id""").fetchall()
    for person, capacity, integrity, depth in founders:
        db.execute('INSERT INTO inner_worlds VALUES(?,?,?,0,?,?)',
                   (person, year, max(10, capacity), min(100, depth * 12), integrity))
        from mandate_sim.world.civilization import record
        record(db, year, 'inner_world_founded', person,
               f'Established inner world (capacity {max(10,capacity)}, integrity {integrity})')
    worlds = db.execute("""SELECT
        w.person,
        w.capacity,
        w.reserve,
        w.ecology,
        w.stability
    FROM inner_worlds w
        JOIN people p ON p.id=w.person WHERE p.death IS NULL ORDER BY w.person""").fetchall()
    for person, capacity, opening, ecology, stability in worlds:
        channel = db.execute("""SELECT
            channel,
            reserve
        FROM qi_channels WHERE person=? AND injury<15
            AND reserve>12 ORDER BY reserve DESC,channel LIMIT 1""", (person,)).fetchone()
        transfer = min(max(0, capacity - opening), max(0, channel[1] - 12), 6) if channel else 0
        if transfer and not energy.withdraw(db, person, channel[0], transfer, 12, healthy=True):
            raise ValueError('Inner-world channel changed')
        available = opening + transfer
        upkeep = min(available, 1 + ecology // 30)
        available -= upkeep
        eligible = db.execute("""SELECT 1 FROM people p WHERE p.id=? AND p.realm<10
            AND EXISTS(SELECT 1 FROM ordinary_practice pr WHERE pr.person=p.id
                       AND pr.year=? AND pr.outcome='practiced')
            AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
            AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            AND NOT EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
            AND (?<>'dawn' OR EXISTS(SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.mastery>=15))""",
                              (person, year, preset)).fetchone()
        practice = min(available, 2, stability // 30) if eligible else 0
        available -= practice
        ecology = max(0, min(100, ecology + (1 if upkeep >= 1 + ecology // 30 else -3)))
        stability = max(0, min(100, stability + (1 if ecology >= 45 and upkeep else -2)))
        db.execute('UPDATE inner_worlds SET reserve=?,ecology=?,stability=? WHERE person=?',
                   (available, ecology, stability, person))
        db.execute('INSERT INTO inner_world_years VALUES(?,?,?,?,?,?,?,?,?,?)',
                   (person, year, opening, channel[0] if channel else None, transfer, upkeep, practice, available, ecology, stability))
        if practice:
            db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10',
                       (practice, person))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    row = db.execute(
        'SELECT founded,capacity,reserve,ecology,stability FROM inner_worlds WHERE person=?', (person,)).fetchone()
    if not row:
        print('No inner world recorded.')
        return
    print(f'Founded {row[0]} | reserve {row[2]}/{row[1]} | ecology {row[3]} | stability {row[4]}')
    rows = db.execute("""SELECT
        year,
        opening,
        transferred,
        upkeep,
        practice,
        closing,
        ecology,
        stability
    FROM inner_world_years WHERE person=? ORDER BY year DESC LIMIT 16 OFFSET ?""", (person, (page - 1) * 15)).fetchall()
    for year, opening, transfer, upkeep, practice, closing, ecology, stability in rows[:15]:
        print(f'{year} | {opening}+{transfer}-{upkeep}-{practice}={closing} | ecology {ecology} | stability {stability}')
    if len(rows) > 15:
        print(f'More inner-world records on page {page+1}.')
