"""Dated institutional editions, written from the author's own mastery."""
from mandate_sim.cultivation import manuscript_studies
from mandate_sim.economy import material_holds
from mandate_sim.institutions import written_languages
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE manuscript_writing(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    organization INTEGER NOT NULL REFERENCES organizations(id),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    previous INTEGER REFERENCES manuscripts(id), previous_date INTEGER,
    output INTEGER REFERENCES manuscripts(id), closed_tick INTEGER, outcome TEXT,
    CHECK((previous IS NULL)=(previous_date IS NULL)),
    CHECK((closed_tick IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX current_manuscript_writing ON manuscript_writing(organization,technique)
    WHERE closed_tick IS NULL;
CREATE INDEX manuscript_replacement_hold ON manuscript_writing(previous) WHERE closed_tick IS NULL;
CREATE TABLE manuscript_editions(
    id INTEGER PRIMARY KEY, manuscript INTEGER NOT NULL REFERENCES manuscripts(id),
    author INTEGER REFERENCES people(id), written INTEGER NOT NULL, expires INTEGER NOT NULL,
    source_event INTEGER UNIQUE REFERENCES events(id), work INTEGER UNIQUE REFERENCES work_orders(id),
    script TEXT, mastery INTEGER CHECK(mastery BETWEEN 0 AND 100),
    origin TEXT NOT NULL, UNIQUE(manuscript,written)
);
CREATE TABLE manuscript_sections(
    edition INTEGER NOT NULL REFERENCES manuscript_editions(id),
    position INTEGER NOT NULL, subject TEXT NOT NULL, content TEXT NOT NULL,
    PRIMARY KEY(edition,position)
);
"""


CITATION_SCHEMA = """
CREATE TABLE manuscript_acquisitions(
    person INTEGER NOT NULL, technique INTEGER NOT NULL,
    edition INTEGER NOT NULL REFERENCES manuscript_editions(id),
    PRIMARY KEY(person,technique), FOREIGN KEY(person,technique) REFERENCES knowledge(person,technique)
);
CREATE TABLE folio_source_editions(
    folio INTEGER PRIMARY KEY REFERENCES folios(id),
    edition INTEGER NOT NULL REFERENCES manuscript_editions(id)
);
CREATE INDEX folio_source_edition_history ON folio_source_editions(edition,folio);
"""


def cite_folio(db, folio, manuscript):
    """Cite folio.

    Parameters: db, folio, manuscript.
    """
    edition = preserve_edition(db, manuscript, 'observed at public copying')
    db.execute('INSERT INTO folio_source_editions VALUES(?,?)', (folio, edition))
    db.execute("""INSERT INTO folio_languages(folio,language,basis)
        SELECT ?,script,'dated manuscript edition' FROM manuscript_editions
        WHERE id=? AND script IS NOT NULL""", (folio, edition))


def cite_learning(db, person, technique, manuscript, folio, source_type, source_id):
    """Cite learning.

    Parameters: db, person, technique, manuscript, folio, source_type, source_id.
    """
    if manuscript is not None:
        edition = preserve_edition(db, manuscript, 'observed during study')
    elif source_type == 'sect vault':
        row = db.execute('SELECT edition FROM vault_edition_sources WHERE copy=?',
                         (source_id,)).fetchone()
        if not row:
            return
        edition = row[0]
    elif folio is not None:
        row = db.execute("""WITH RECURSIVE lineage(id) AS (
                SELECT ? UNION SELECT f.parent_folio FROM folios f JOIN lineage l ON l.id=f.id
                WHERE f.parent_folio IS NOT NULL)
            SELECT s.edition FROM lineage l JOIN folio_source_editions s ON s.folio=l.id LIMIT 1""",
                         (folio,)).fetchone()
        if not row:
            return
        edition = row[0]
    else:
        return
    db.execute('INSERT INTO manuscript_acquisitions VALUES(?,?,?)', (person, technique, edition))


def preserve_edition(db, manuscript, origin, event=None, work=None):
    """Preserve edition.

    Parameters: db, manuscript, origin, event, work.
    """
    author, written, expires, technique, site = db.execute("""SELECT
        m.author,
        m.written,
        m.expires,
        m.technique,
        o.home
    FROM manuscripts m
        JOIN organizations o ON o.id=m.organization WHERE m.id=?""", (manuscript,)).fetchone()
    existing = db.execute('SELECT id FROM manuscript_editions WHERE manuscript=? AND written=?',
                          (manuscript, written)).fetchone()
    if existing:
        return existing[0]
    script = mastery = None
    if event is not None:
        script = written_languages.language(db, site)
        mastery = db.execute('SELECT mastery FROM knowledge WHERE person=? AND technique=?',
                             (author, technique)).fetchone()[0]
    edition = db.execute("""INSERT INTO manuscript_editions
        (manuscript,author,written,expires,source_event,work,script,mastery,origin)
        VALUES(?,?,?,?,?,?,?,?,?)""",
                         (manuscript, author, written, expires, event, work, script, mastery, origin)).lastrowid
    if event is not None:
        form = db.execute('SELECT breathing,circulation,concentration FROM technique_forms WHERE technique=?',
                          (technique,)).fetchone()
        if form:
            db.executemany('INSERT INTO manuscript_sections VALUES(?,?,?,?)',
                           [(edition, i, subject, content) for i, (subject, content) in enumerate(
                               zip(('breathing', 'circulation', 'concentration'), form), 1)])
    return edition


def candidate(db, person, site, organization, technique, year):
    """Candidate.

    Parameters: db, person, site, organization, technique, year.
    """
    return db.execute("""SELECT
        m.id,
        m.written,
        t.difficulty
    FROM memberships a
        JOIN organizations o ON o.id=a.organization
        JOIN knowledge k ON k.person=a.person AND k.technique=?
        JOIN techniques t ON t.id=k.technique
        LEFT JOIN manuscripts m ON m.organization=o.id AND m.technique=t.id
        WHERE a.person=? AND o.id=? AND o.home=? AND o.dissolved IS NULL
          AND k.mastery>=42 AND t.lost_year IS NULL AND (m.id IS NULL OR m.expires<?)""",
                      (technique, person, organization, site, year + 10)).fetchone()


def schedule(db, year, person, site, organization, technique):
    """Schedule.

    Parameters: db, year, person, site, organization, technique.
    """
    row = candidate(db, person, site, organization, technique, year)
    if not row or db.execute("""SELECT 1 FROM manuscript_writing WHERE organization=?
            AND technique=? AND closed_tick IS NULL""", (organization, technique)).fetchone():
        return False
    previous, date, difficulty = row
    if previous is not None and not manuscript_studies.available(db, previous):
        return False
    db.execute('SAVEPOINT manuscript_preservation')
    try:
        work = tasks.start(db, actor=person, site=site, activity='write manuscript', slot='instruction',
                           now=scheduler.year_tick(year), duration=30 + min(90, max(0, difficulty)),
                           context={'organization': organization, 'technique': technique},
                           motive='preserve a mastered technique for fellow members')
        if not work or not material_holds.reserve(db, work, 'paper', 1):
            raise tasks.Unavailable('Writing time or paper unavailable')
        db.execute("""INSERT INTO manuscript_writing(work,organization,technique,previous,previous_date)
            VALUES(?,?,?,?,?)""", (work, organization, technique, previous, date))
        return True
    except tasks.Unavailable:
        db.execute('ROLLBACK TO manuscript_preservation')
        return False
    finally:
        db.execute('RELEASE manuscript_preservation')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    organization, technique, previous, date = db.execute("""SELECT
        organization,
        technique,
        previous,
        previous_date
    FROM manuscript_writing WHERE work=? AND closed_tick IS NULL""", (order.id,)).fetchone()
    current = candidate(db, order.actor, order.site, organization, technique, year)
    if not current or current[:2] != (previous, date):
        return tasks.Outcome('Membership, mastery or archive edition changed', 'interrupted', 0)
    if previous is not None:
        preserve_edition(db, previous, 'observed before renewal')
        db.execute('UPDATE manuscripts SET author=?,written=?,expires=? WHERE id=?',
                   (order.actor, year, year + 55, previous))
        manuscript = previous
    else:
        manuscript = db.execute("""INSERT INTO manuscripts(technique,organization,author,written,expires)
            VALUES(?,?,?,?,?)""", (technique, organization, order.actor, year, year + 55)).lastrowid
    source = record(db, year, 'manuscript_written', order.actor,
                    f'Work #{order.id} preserved technique #{technique} in manuscript #{manuscript} for organization #{organization}')
    edition = preserve_edition(db, manuscript, 'personal mastery', source, order.id)
    db.execute('UPDATE manuscript_writing SET output=? WHERE work=?', (manuscript, order.id))
    return tasks.Outcome(f'Manuscript #{manuscript} edition #{edition} written')


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    material_holds.settle(db, order.id, tick, consume=status == 'completed')
    db.execute('UPDATE manuscript_writing SET closed_tick=?,outcome=? WHERE work=? AND closed_tick IS NULL',
               (tick, status, order.id))


def inspect(db, manuscript, page=1):
    """Inspect.

    Parameters: db, manuscript, page.
    """
    for eid, author, date, expires, source, work, script, mastery, origin in page_rows(db, """
        SELECT id,author,written,expires,source_event,work,script,mastery,origin FROM manuscript_editions
        WHERE manuscript=? ORDER BY written DESC,id DESC""", (manuscript,), page):
        print(f'Edition #{eid} | {date} to {expires} | author {author or "unknown"} | {origin}'
              f' | {script or "script unrecorded"} | mastery {mastery if mastery is not None else "unknown"}'
              f' | event {source or "unrecorded"} | work {work or "unrecorded"}')
        for position, subject, content in db.execute("""SELECT
            position,
            subject,
            content
        FROM manuscript_sections
                WHERE edition=? ORDER BY position""", (eid,)):
            print(f'  {position}. {subject} | {content}')
