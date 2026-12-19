"""Calligraphic restoration of deteriorating archive folios."""
from mandate_sim.economy.workshops import adjust
from mandate_sim.institutions import written_languages

SCHEMA = """
CREATE TABLE calligraphic_editions(
    folio INTEGER PRIMARY KEY REFERENCES folios(id),
    source INTEGER NOT NULL REFERENCES folios(id),
    scribe INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    literacy INTEGER NOT NULL CHECK(literacy BETWEEN 0 AND 100),
    source_condition INTEGER NOT NULL CHECK(source_condition BETWEEN 0 AND 100),
    edition_condition INTEGER NOT NULL CHECK(edition_condition BETWEEN 1 AND 100),
    CHECK(folio<>source)
);
CREATE INDEX calligraphic_source_history ON calligraphic_editions(source,year DESC);
"""


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity

    archives = db.execute(
        """SELECT
            id,
            settlement,
            archivist
        FROM libraries WHERE closed IS NULL ORDER BY id""").fetchall()
    for library, site, scribe in archives:
        staff = db.execute("""SELECT p.comprehension,coalesce(a.literacy,0) FROM people p
            LEFT JOIN academic_profiles a ON a.person=p.id WHERE p.id=? AND p.home=? AND p.death IS NULL
              AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)""",
                           (scribe, site)).fetchone()
        if not staff or staff[1] < 45:
            continue
        slots = labor_capacity.service_slots(db, year, (scribe,), 'archive services', 4)
        if not slots:
            continue
        candidates = db.execute("""SELECT
            f.id,
            f.technique,
            f.condition
        FROM shelved_folios f WHERE f.library=?
            AND f.expires>=? AND f.condition BETWEEN 15 AND 65
            AND NOT EXISTS(SELECT 1 FROM folios child WHERE child.parent_folio=f.id AND child.expires>=?
                AND child.condition>f.condition)
            ORDER BY f.condition,f.id""", (library, year, year)).fetchall()
        for source, technique, condition in candidates:
            script = written_languages.folio_language(db, source)
            if written_languages.skill(db, scribe, script, year) < 45:
                continue
            if not adjust(db, site, 'paper', -1):
                break
            comprehension, literacy = staff
            quality = min(100, max(condition + 1, 35 + literacy // 3 + comprehension // 6))
            edition = db.execute("""INSERT INTO folios(library,technique,parent_folio,copied,expires,condition)
                VALUES(?,?,?,?,?,?)""", (library, technique, source, year, year + 28, quality)).lastrowid
            db.execute('INSERT INTO calligraphic_editions VALUES(?,?,?,?,?,?,?)',
                       (edition, source, scribe, year, literacy, condition, quality))
            labor_capacity.record_service(db, year, scribe, 'archive services',
                                          'calligraphic edition', edition)
            break


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        year,
        folio,
        source,
        source_condition,
        edition_condition
    FROM calligraphic_editions
        WHERE scribe=? ORDER BY year DESC,folio DESC LIMIT 16 OFFSET ?""", (person, (page - 1) * 15)).fetchall()
    for year, folio, source, before, after in rows[:15]:
        print(f'{year} | edition #{folio} of #{source} | condition {before}->{after}')
    if len(rows) > 15:
        print(f'More editions on page {page+1}.')
