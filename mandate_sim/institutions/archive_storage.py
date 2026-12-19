"""Capacity-limited public folio and civic-record preservation."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE archive_storage_years(
    library INTEGER NOT NULL REFERENCES libraries(id), year INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0), active_before INTEGER NOT NULL CHECK(active_before>=0),
    protected INTEGER NOT NULL CHECK(protected>=0), retired INTEGER NOT NULL CHECK(retired>=0),
    active_after INTEGER NOT NULL CHECK(active_after>=0),
    PRIMARY KEY(library,year)
);
CREATE TABLE archive_folio_retirements(
    folio INTEGER PRIMARY KEY REFERENCES folios(id), library INTEGER NOT NULL REFERENCES libraries(id),
    year INTEGER NOT NULL, condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    reason TEXT NOT NULL
);
CREATE TABLE archive_chronicle_custody(
    chronicle INTEGER PRIMARY KEY REFERENCES local_chronicles(id),
    library INTEGER NOT NULL REFERENCES libraries(id), admitted INTEGER NOT NULL,
    condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    retired INTEGER, reason TEXT,
    CHECK((retired IS NULL)=(reason IS NULL))
);
CREATE INDEX active_chronicle_storage ON archive_chronicle_custody(library,condition,chronicle)
    WHERE retired IS NULL;
CREATE TABLE archive_chronicle_storage_years(
    library INTEGER NOT NULL REFERENCES libraries(id), year INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0), active_before INTEGER NOT NULL CHECK(active_before>=0),
    admitted INTEGER NOT NULL CHECK(admitted>=0), retired INTEGER NOT NULL CHECK(retired>=0),
    active_after INTEGER NOT NULL CHECK(active_after>=0),
    PRIMARY KEY(library,year)
);
CREATE INDEX archive_storage_history ON archive_storage_years(library,year DESC);
CREATE INDEX archive_chronicle_history ON archive_chronicle_storage_years(library,year DESC);
"""


def capacity(db, library, town, school):
    """Capacity.

    Parameters: db, library, town, school.
    """
    population = db.execute('SELECT population FROM settlements WHERE id=?', (town,)).fetchone()[0]
    facility = db.execute('''SELECT coalesce(max(condition),0) FROM civic_facilities
        WHERE settlement=? AND building='Trade School' AND closed IS NULL''', (town,)).fetchone()[0]
    furniture = db.execute('''SELECT count(*) FROM ordinary_objects WHERE school=?
        AND product='writing desk' AND retired IS NULL AND condition>=30''', (school,)).fetchone()[0]
    return max(12, min(120, 10 + population // 80 + facility // 10 + furniture * 4))


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        id,
        settlement,
        school
    FROM libraries
        WHERE closed IS NULL ORDER BY id''').fetchall()
    for library, town, school in rows:
        if db.execute('SELECT 1 FROM archive_storage_years WHERE library=? AND year=?',
                      (library, year)).fetchone():
            continue
        limit = capacity(db, library, town, school)
        active = db.execute('''SELECT count(*) FROM folios WHERE library=?
            AND expires>=? AND condition>0''', (library, year)).fetchone()[0]
        protected = db.execute('''SELECT count(DISTINCT f.id) FROM folios f
            WHERE f.library=? AND f.expires>=? AND f.condition>0 AND (
              EXISTS(SELECT 1 FROM folio_loans l WHERE l.folio=f.id AND l.closed IS NULL)
              OR EXISTS(SELECT 1 FROM archive_bookings b WHERE b.folio=f.id AND b.closed IS NULL)
              OR EXISTS(SELECT 1 FROM archive_copy_agreements a WHERE a.folio=f.id AND a.delivered IS NULL)
              OR EXISTS(SELECT 1 FROM archive_folio_copy_work w
                  WHERE w.manuscript=f.source_manuscript AND w.closed_tick IS NULL))''',
                               (library, year)).fetchone()[0]
        excess = max(0, active - limit)
        retired = 0
        candidates = db.execute('''SELECT
            f.id,
            f.technique,
            f.condition
        FROM folios f WHERE f.library=? AND f.expires>=? AND f.condition>0
              AND NOT EXISTS(SELECT 1 FROM folio_loans l WHERE l.folio=f.id AND l.closed IS NULL)
              AND NOT EXISTS(SELECT 1 FROM archive_bookings b WHERE b.folio=f.id AND b.closed IS NULL)
              AND NOT EXISTS(SELECT 1 FROM archive_copy_agreements a WHERE a.folio=f.id AND a.delivered IS NULL)
              AND NOT EXISTS(SELECT 1 FROM archive_folio_copy_work w
                  WHERE w.manuscript=f.source_manuscript AND w.closed_tick IS NULL)
            ORDER BY (SELECT count(*) FROM folios x WHERE x.technique=f.technique
                AND x.expires>=? AND x.condition>0) DESC,f.condition,f.expires,f.id''',
                                (library, year, year)).fetchall()
        for folio, technique, condition in candidates:
            if retired >= excess:
                break
            # Recheck after every retirement, including earlier rotations in this library.
            if not db.execute('''SELECT 1 FROM folios f JOIN libraries l ON l.id=f.library
                    WHERE f.id<>? AND f.technique=? AND f.expires>=? AND f.condition>=15
                      AND l.closed IS NULL AND NOT EXISTS(
                        SELECT 1 FROM folio_loans b WHERE b.folio=f.id AND b.closed IS NULL)
                UNION ALL SELECT 1 FROM manuscripts m JOIN organizations o ON o.id=m.organization
                    WHERE m.technique=? AND m.written<=? AND m.expires>=? AND o.dissolved IS NULL
                LIMIT 1''', (folio, technique, year, technique, year, year)).fetchone():
                continue
            db.execute('UPDATE folios SET expires=min(expires,?) WHERE id=?', (year - 1, folio))
            db.execute('''INSERT INTO archive_folio_retirements
                VALUES(?,?,?,?,?)''', (folio, library, year, condition,
                                       'capacity rotation; another usable source survives'))
            retired += 1
        after = active - retired
        db.execute('INSERT INTO archive_storage_years VALUES(?,?,?,?,?,?,?)',
                   (library, year, limit, active, protected, retired, after))
        if retired:
            record(db, year, 'archive_storage_rotation', None,
                   f'Archive #{library} retired {retired} recoverable excess folios; {after}/{limit} remain')
    settle_chronicles(db, year)


def ensure_chronicle_schema(db):
    """Install the additive chronicle tables for folio-only historical saves."""
    # Additive creation keeps saves that already installed the earlier folio-only
    # storage feature compatible with the expanded historical-record contract.
    db.execute('''CREATE TABLE IF NOT EXISTS archive_chronicle_custody(
        chronicle INTEGER PRIMARY KEY REFERENCES local_chronicles(id),
        library INTEGER NOT NULL REFERENCES libraries(id), admitted INTEGER NOT NULL,
        condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
        retired INTEGER, reason TEXT, CHECK((retired IS NULL)=(reason IS NULL)))''')
    db.execute('''CREATE INDEX IF NOT EXISTS active_chronicle_storage
        ON archive_chronicle_custody(library,condition,chronicle) WHERE retired IS NULL''')
    db.execute('''CREATE TABLE IF NOT EXISTS archive_chronicle_storage_years(
        library INTEGER NOT NULL REFERENCES libraries(id), year INTEGER NOT NULL,
        capacity INTEGER NOT NULL CHECK(capacity>0), active_before INTEGER NOT NULL CHECK(active_before>=0),
        admitted INTEGER NOT NULL CHECK(admitted>=0), retired INTEGER NOT NULL CHECK(retired>=0),
        active_after INTEGER NOT NULL CHECK(active_after>=0), PRIMARY KEY(library,year))''')
    db.execute('''CREATE INDEX IF NOT EXISTS archive_chronicle_history
        ON archive_chronicle_storage_years(library,year DESC)''')


def settle_chronicles(db, year):
    """Admit and preserve written civic history under bounded archive custody."""
    ensure_chronicle_schema(db)
    admitted = db.execute('''INSERT OR IGNORE INTO archive_chronicle_custody
        (chronicle,library,admitted,condition)
        SELECT c.id,l.id,?,min(100,70+c.clarity/3) FROM local_chronicles c
        JOIN libraries l ON l.id=(SELECT min(x.id) FROM libraries x
            WHERE x.settlement=c.site AND x.closed IS NULL)
        WHERE c.year<=? ORDER BY c.year,c.id RETURNING library''', (year, year)).fetchall()
    admitted_by_library = {}
    for (library,) in admitted:
        admitted_by_library[library] = admitted_by_library.get(library, 0) + 1
    libraries = db.execute('''SELECT l.id,l.settlement,l.school,
            coalesce(f.pollution,0),coalesce(max(c.condition),0)
        FROM libraries l LEFT JOIN field_sources f ON f.site=l.settlement
        LEFT JOIN civic_facilities c ON c.settlement=l.settlement
            AND c.building='Trade School' AND c.closed IS NULL
        WHERE l.closed IS NULL GROUP BY l.id ORDER BY l.id''').fetchall()
    for library, town, school, pollution, facility in libraries:
        if db.execute('''SELECT 1 FROM archive_chronicle_storage_years
            WHERE library=? AND year=?''', (library, year)).fetchone():
            continue
        active_before = db.execute('''SELECT count(*) FROM archive_chronicle_custody
            WHERE library=? AND retired IS NULL''', (library,)).fetchone()[0]
        admitted_count = admitted_by_library.get(library, 0)
        decay = 1 + pollution // 40 + max(0, 50 - facility) // 25
        db.execute('''UPDATE archive_chronicle_custody SET condition=max(0,condition-?)
            WHERE library=? AND retired IS NULL AND admitted<?''', (decay, library, year))
        limit = max(8, capacity(db, library, town, school) // 3)
        excess = max(0, active_before - limit)
        retired = 0
        candidates = db.execute('''SELECT
            a.chronicle,
            a.condition,
            c.year
        FROM archive_chronicle_custody a
            JOIN local_chronicles c ON c.id=a.chronicle
            WHERE a.library=? AND a.retired IS NULL AND c.year<=?-12
            ORDER BY a.condition,c.year,a.chronicle''', (library, year)).fetchall()
        for chronicle, condition, created in candidates:
            if retired >= excess:
                break
            db.execute('''UPDATE archive_chronicle_custody SET retired=?,reason=?
                WHERE chronicle=? AND retired IS NULL''',
                       (year, 'capacity rotation; underlying civic source remains', chronicle))
            retired += 1
        after = active_before - retired
        db.execute('''INSERT INTO archive_chronicle_storage_years
            VALUES(?,?,?,?,?,?,?)''', (library, year, limit, active_before, admitted_count, retired, after))
        if retired:
            record(db, year, 'chronicle_storage_rotation', None,
                   f'Archive #{library} retired {retired} older civic chronicles; {after}/{limit} remain')


def inspect(db, library, page=1):
    """Inspect.

    Parameters: db, library, page.
    """
    ensure_chronicle_schema(db)
    for year, capacity_limit, before, protected, retired, after in page_rows(db, """
        SELECT year,capacity,active_before,protected,retired,active_after
        FROM archive_storage_years WHERE library=? ORDER BY year DESC
    """, (library,), page):
        print(f'{year} | capacity {capacity_limit} | active {before}->{after} | '
              f'protected {protected} | retired {retired}')
        for folio, condition, reason in db.execute('''SELECT
            folio,
            condition,
            reason
        FROM archive_folio_retirements WHERE library=? AND year=? ORDER BY folio''', (library, year)):
            print(f'  Folio #{folio} | condition {condition} | {reason}')
    for year, limit, before, admitted, retired, after in page_rows(db, """
        SELECT year,capacity,active_before,admitted,retired,active_after
        FROM archive_chronicle_storage_years WHERE library=? ORDER BY year DESC
    """, (library,), page):
        print(f'{year} chronicles | capacity {limit} | active {before}->{after} | '
              f'admitted {admitted} | retired {retired}')
        for chronicle, condition, reason in db.execute('''SELECT
            chronicle,
            condition,
            reason
        FROM archive_chronicle_custody WHERE library=? AND retired=? ORDER BY chronicle''',
                                                       (library, year)):
            print(f'  Chronicle #{chronicle} | condition {condition} | {reason}')
