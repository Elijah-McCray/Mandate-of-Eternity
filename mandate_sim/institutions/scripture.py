"""Scholarly annotations preserve technique explanations alongside folios."""
from mandate_sim.economy.workshops import adjust
from mandate_sim.institutions import written_languages

SCHEMA = """
CREATE TABLE scripture_annotations(
    id INTEGER PRIMARY KEY,
    folio INTEGER NOT NULL REFERENCES folios(id),
    author INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    mastery INTEGER NOT NULL CHECK(mastery>=40),
    clarity INTEGER NOT NULL CHECK(clarity BETWEEN 1 AND 8),
    UNIQUE(folio)
);
CREATE TABLE annotation_readings(
    annotation INTEGER NOT NULL REFERENCES scripture_annotations(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    mastery_bonus INTEGER NOT NULL CHECK(mastery_bonus BETWEEN 1 AND 8),
    PRIMARY KEY(annotation,person,year)
);
"""


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity

    for library, site, scribe in db.execute('''SELECT
        id,
        settlement,
        archivist
    FROM libraries
            WHERE closed IS NULL ORDER BY id''').fetchall():
        slots = labor_capacity.service_slots(db, year, (scribe,), 'archive services', 4)
        if not slots:
            continue
        candidates = db.execute("""SELECT
            f.id,
            k.mastery
        FROM shelved_folios f JOIN knowledge k
            ON k.technique=f.technique AND k.person=? JOIN people p ON p.id=k.person
            WHERE f.library=? AND f.expires>=? AND f.condition>=20 AND k.mastery>=40
              AND p.death IS NULL AND p.home=?
              AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS(SELECT 1 FROM scripture_annotations a WHERE a.folio=f.id)
            ORDER BY k.mastery DESC,f.id""", (scribe, library, year, site)).fetchall()
        for folio, mastery in candidates:
            if written_languages.skill(db, scribe, written_languages.folio_language(db, folio), year) < 45:
                continue
            if not adjust(db, site, 'paper', -1):
                break
            annotation = db.execute('''INSERT INTO scripture_annotations(folio,author,year,mastery,clarity)
                VALUES(?,?,?,?,?)''', (folio, scribe, year, mastery, min(8, 1 + mastery // 15))).lastrowid
            labor_capacity.record_service(db, year, scribe, 'archive services',
                                          'scripture annotation', annotation)
            break


def bonus(db, folio, year):
    """Bonus.

    Parameters: db, folio, year.
    """
    row = db.execute('SELECT id,clarity FROM scripture_annotations WHERE folio=? AND year<=?',
                     (folio, year)).fetchone()
    return row if row else (None, 0)


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT
        id,
        folio,
        year,
        mastery,
        clarity
    FROM scripture_annotations WHERE author=?
        ORDER BY year DESC,id DESC LIMIT 16 OFFSET ?''', (person, (page - 1) * 15)).fetchall()
    for identity, folio, year, mastery, clarity in rows[:15]:
        print(f'{year} | annotation #{identity} on folio #{folio} | mastery {mastery} | clarity {clarity}')
    if len(rows) > 15:
        print(f'More annotations on page {page+1}.')
