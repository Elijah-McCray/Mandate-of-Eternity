"""Local chronicles preserve sourced public events in written form."""
from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import labor_capacity
from mandate_sim.institutions import written_languages

SCHEMA = """
CREATE TABLE local_chronicles(
    id INTEGER PRIMARY KEY, site INTEGER NOT NULL REFERENCES settlements(id),
    author INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL, event_year INTEGER NOT NULL,
    disaster INTEGER REFERENCES disasters(id), festival INTEGER REFERENCES festivals(id),
    memorial INTEGER REFERENCES memorials(person), clarity INTEGER NOT NULL CHECK(clarity BETWEEN 1 AND 100),
    CHECK((disaster IS NOT NULL)+(festival IS NOT NULL)+(memorial IS NOT NULL)=1),
    CHECK(event_year<=year), UNIQUE(disaster), UNIQUE(festival), UNIQUE(memorial), UNIQUE(site,year)
);
CREATE INDEX local_chronicle_history ON local_chronicles(site,event_year DESC,id DESC);
"""

READING_SCHEMA = """
CREATE TABLE chronicle_readings(
    chronicle INTEGER NOT NULL REFERENCES local_chronicles(id),
    person INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    accuracy INTEGER NOT NULL CHECK(accuracy BETWEEN 1 AND 100), PRIMARY KEY(chronicle,person)
);
CREATE INDEX chronicle_reader_history ON chronicle_readings(person,year DESC);
"""


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    rows = db.execute("""WITH candidates AS (SELECT p.home,p.id,p.comprehension+coalesce(a.literacy,0) skill
        FROM people p JOIN professions f ON f.person=p.id AND f.profession='scribe'
        LEFT JOIN academic_profiles a ON a.person=p.id
        WHERE p.death IS NULL AND p.home IS NOT NULL AND p.birth<=?-18
          AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ) SELECT home,id,skill FROM candidates ORDER BY home,skill DESC,id""", (year,)).fetchall()
    by_site = {}
    for site, author, skill in rows:
        by_site.setdefault(site, []).append((author, skill))
    for site, candidates in by_site.items():
        if db.execute('SELECT 1 FROM local_chronicles WHERE site=? AND year=?', (site, year)).fetchone():
            continue
        source = db.execute("""SELECT
            kind,
            identity,
            event_year
        FROM (
            SELECT 'disaster' kind,d.id identity,d.began event_year,3 priority FROM disasters d
              WHERE d.settlement=? AND d.began BETWEEN ? AND ?
                AND NOT EXISTS(SELECT 1 FROM local_chronicles c WHERE c.disaster=d.id)
            UNION ALL SELECT 'festival',f.id,f.year,1 FROM festivals f JOIN civic_traditions t ON t.id=f.tradition
              WHERE t.settlement=? AND f.success=1 AND f.year BETWEEN ? AND ?
                AND NOT EXISTS(SELECT 1 FROM local_chronicles c WHERE c.festival=f.id)
            UNION ALL SELECT 'memorial',m.person,m.year,2 FROM memorials m
              WHERE m.settlement=? AND m.year BETWEEN ? AND ?
                AND NOT EXISTS(SELECT 1 FROM local_chronicles c WHERE c.memorial=m.person)
            ) ORDER BY priority DESC,event_year,identity LIMIT 1""",
                            (site, year - 10, year, site, year - 10, year, site, year - 10, year)).fetchone()
        available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                                 'archive services', 4)
        if not source or not available or not adjust(db, site, 'paper', -1):
            continue
        author = available[0]
        skill = next(row[1] for row in candidates if row[0] == author)
        kind, identity, event_year = source
        refs = [identity if kind == k else None for k in ('disaster', 'festival', 'memorial')]
        chronicle = db.execute("""INSERT INTO local_chronicles
            (site,author,year,event_year,disaster,festival,memorial,clarity)
            VALUES(?,?,?,?,?,?,?,?)""", (site, author, year, event_year, *refs,
                                         min(100, max(1, skill // 2)))).lastrowid
        labor_capacity.record_service(
            db, year, author, 'archive services', 'local chronicle', chronicle)
    read(db, year)


def read(db, year):
    """Read.

    Parameters: db, year.
    """
    from mandate_sim.institutions import archive_storage
    archive_storage.ensure_chronicle_schema(db)
    sites = db.execute(
        'SELECT DISTINCT site FROM local_chronicles WHERE year<=? ORDER BY site', (year,)).fetchall()
    for (site,) in sites:
        script = written_languages.language(db, site)
        readers = db.execute("""SELECT p.id,coalesce(a.literacy,0),p.comprehension FROM people p
            LEFT JOIN academic_profiles a ON a.person=p.id WHERE p.home=? AND p.death IS NULL
              AND p.birth<=?-16 AND coalesce(a.literacy,0)>=45
              AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY (p.id*313+?)%1009,p.id LIMIT 8""", (site, year, year)).fetchall()
        for person, literacy, mind in readers:
            if written_languages.skill(db, person, script, year) < 45:
                continue
            source = db.execute("""SELECT
                c.id,
                c.clarity
            FROM local_chronicles c WHERE c.site=? AND c.year<=?
                AND NOT EXISTS(SELECT 1 FROM chronicle_readings r WHERE r.chronicle=c.id AND r.person=?)
                AND NOT EXISTS(SELECT 1 FROM archive_chronicle_custody a
                    WHERE a.chronicle=c.id AND a.retired IS NOT NULL)
                ORDER BY c.event_year DESC,c.id DESC LIMIT 1""", (site, year, person)).fetchone()
            if source:
                db.execute('INSERT INTO chronicle_readings VALUES(?,?,?,?)',
                           (source[0], person, year, min(100, max(1, (source[1] + literacy + mind) // 3))))


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        year,
        event_year,
        author,
        disaster,
        festival,
        memorial,
        clarity
    FROM local_chronicles
        WHERE site=? ORDER BY year DESC,id DESC LIMIT 16 OFFSET ?""", (site, (page - 1) * 15)).fetchall()
    for year, event_year, author, disaster, festival, memorial, clarity in rows[:15]:
        source = f'disaster #{disaster}' if disaster is not None else (
            f'festival #{festival}' if festival is not None else f'memorial #{memorial}')
        print(f'{year} | scribe #{author} | {source} in {event_year} | clarity {clarity}')
    if len(rows) > 15:
        print(f'More chronicles on page {page+1}.')
