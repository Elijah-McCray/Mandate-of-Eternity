"""Authored cultural works, revisions, and local performances."""

from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import labor_capacity
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE cultural_works(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    author INTEGER NOT NULL REFERENCES people(id), tradition INTEGER NOT NULL REFERENCES civic_traditions(id),
    parent INTEGER REFERENCES cultural_works(id), created INTEGER NOT NULL,
    form TEXT NOT NULL CHECK(form IN ('oral verse','melody','written chronicle')),
    quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100)
);
CREATE INDEX works_by_tradition ON cultural_works(tradition,created DESC);
CREATE TABLE cultural_performances(
    festival INTEGER PRIMARY KEY REFERENCES festivals(id), work INTEGER NOT NULL REFERENCES cultural_works(id),
    performer INTEGER NOT NULL REFERENCES people(id), reception INTEGER NOT NULL CHECK(reception BETWEEN 1 AND 5)
);
"""


def compose(db, year):
    """Compose.

    Parameters: db, year.
    """
    traditions = db.execute('''SELECT
        t.id,
        t.settlement,
        t.kind
    FROM civic_traditions t
        WHERE EXISTS(SELECT 1 FROM festivals f WHERE f.tradition=t.id AND f.success=1 AND f.year=?)
        ORDER BY t.id''', (year,)).fetchall()
    for tradition, town, kind in traditions:
        authors = db.execute('''SELECT p.id,p.comprehension,coalesce(a.literacy,0),f.profession
            FROM people p JOIN professions f ON f.person=p.id LEFT JOIN academic_profiles a ON a.person=p.id
            WHERE p.home=? AND p.death IS NULL AND f.profession IN ('scribe','artisan') AND ?-p.birth>=18
              AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY p.comprehension+coalesce(a.literacy,0) DESC,p.id''', (town, year)).fetchall()
        available = labor_capacity.service_slots(db, year, [row[0] for row in authors],
                                                 'cultural composition', 4)
        if not available:
            continue
        person = available[0]
        _, mind, literacy, trade = next(row for row in authors if row[0] == person)
        prior = db.execute('''SELECT
            id,
            quality
        FROM cultural_works WHERE tradition=?
            ORDER BY quality DESC,created DESC,id DESC LIMIT 1''', (tradition,)).fetchone()
        if prior and prior[1] >= 95:
            continue
        form = 'written chronicle' if trade == 'scribe' and literacy >= 45 else 'melody' if kind == 'lantern' else 'oral verse'
        if form == 'written chronicle' and not adjust(db, town, 'paper', -2):
            form = 'oral verse'
        quality = min(100, 20 + mind // 3 + literacy // 5 +
                      (min(8, prior[1] // 12) if prior else 0))
        work = db.execute('''INSERT INTO cultural_works(settlement,author,tradition,parent,created,form,quality)
            VALUES(?,?,?,?,?,?,?)''', (town, person, tradition, prior[0] if prior else None, year, form, quality)).lastrowid
        labor_capacity.record_service(
            db, year, person, 'cultural composition', 'cultural work', work)
        record(db, year, 'cultural_work_composed', person,
               f'Composed {form} #{work} for tradition #{tradition}')


def perform(db, festival, town, year):
    """Perform.

    Parameters: db, festival, town, year.
    """
    work = db.execute('''SELECT
        w.id,
        w.quality
    FROM cultural_works w JOIN festivals f ON f.tradition=w.tradition
        WHERE f.id=? AND w.created<? ORDER BY w.quality DESC,w.created DESC,w.id DESC LIMIT 1''',
                      (festival, year)).fetchone()
    if not work:
        return 0
    performers = db.execute('''SELECT
        p.id,
        p.comprehension
    FROM people p JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND f.profession IN ('scribe','artisan') AND ?-p.birth>=16
          AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY p.comprehension DESC,p.id''', (town, year)).fetchall()
    available = labor_capacity.service_slots(db, year, [row[0] for row in performers],
                                             'festival performance', 12)
    if not available:
        return 0
    performer = available[0]
    comprehension = next(row[1] for row in performers if row[0] == performer)
    reception = max(1, min(5, (work[1] + comprehension // 5) // 22))
    db.execute('INSERT INTO cultural_performances VALUES(?,?,?,?)',
               (festival, work[0], performer, reception))
    labor_capacity.record_service(db, year, performer, 'festival performance', 'festival', festival)
    return min(2, reception // 2)


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, author, tradition, parent, year, form, quality in db.execute('''SELECT
        id,
        author,
        tradition,
        parent,
        created,
        form,
        quality
    FROM cultural_works WHERE settlement=? ORDER BY created DESC,id DESC
        LIMIT 15 OFFSET ?''', (town, (page - 1) * 15)):
        print(f'Work #{identity} | {form} | {year} | author #{author} | tradition #{tradition} '
              f'| parent {parent or "-"} | quality {quality}')
        for festival, performer, reception in db.execute('''SELECT
            festival,
            performer,
            reception
        FROM cultural_performances
            WHERE work=? ORDER BY festival DESC LIMIT 4''', (identity,)):
            print(f'  Festival #{festival} | performer #{performer} | reception {reception}')
