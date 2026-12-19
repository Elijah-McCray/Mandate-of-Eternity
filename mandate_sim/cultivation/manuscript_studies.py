"""Reserve an organizational manuscript for a scheduled period of study."""

from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows


SCHEMA = """
CREATE TABLE manuscript_studies(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    manuscript INTEGER NOT NULL REFERENCES manuscripts(id),
    organization INTEGER NOT NULL REFERENCES organizations(id),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    copy_year INTEGER NOT NULL, closed_tick INTEGER, outcome TEXT,
    CHECK((closed_tick IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX manuscript_study_place ON manuscript_studies(manuscript) WHERE closed_tick IS NULL;
CREATE INDEX manuscript_study_history ON manuscript_studies(manuscript,work DESC);
"""

ACCESS_SCHEMA = """
CREATE VIEW manuscript_bookings AS
    SELECT manuscript,work,copy_year,closed_tick FROM manuscript_studies
    UNION ALL SELECT manuscript,work,copy_year,closed_tick FROM technique_replications
        WHERE manuscript IS NOT NULL
    UNION ALL SELECT a.manuscript,a.work,d.written,a.closed_tick FROM archive_folio_copy_work a
        LEFT JOIN archive_source_dates d ON d.work=a.work;
CREATE TABLE archive_source_dates(
    work INTEGER PRIMARY KEY REFERENCES archive_folio_copy_work(work),
    written INTEGER NOT NULL
);
CREATE INDEX manuscript_sponsor_active ON manuscript_studies(organization,work) WHERE closed_tick IS NULL;
"""


def available(db, manuscript):
    """Available.

    Parameters: db, manuscript.
    """
    return db.execute("""SELECT 1 FROM manuscript_bookings
        WHERE manuscript=? AND closed_tick IS NULL
        UNION ALL SELECT 1 FROM manuscript_writing WHERE previous=? AND closed_tick IS NULL
        LIMIT 1""", (manuscript, manuscript)).fetchone() is None


def bookings(db, manuscript, page=1):
    """Bookings.

    Parameters: db, manuscript, page.
    """
    for work, actor, activity, written, start, due, closed, state in page_rows(db, """
        SELECT b.work,w.actor,w.activity,b.copy_year,w.started,w.due,b.closed_tick,w.status
        FROM manuscript_bookings b JOIN work_orders w ON w.id=b.work
        WHERE b.manuscript=?
        UNION ALL SELECT m.work,w.actor,w.activity,m.previous_date,w.started,w.due,m.closed_tick,w.status
        FROM manuscript_writing m JOIN work_orders w ON w.id=m.work
        WHERE m.previous=? ORDER BY 1 DESC""", (manuscript, manuscript), page):
        date = written if written is not None else 'not recorded'
        end = f'closed {closed}' if closed is not None else f'due {due}'
        print(
            f'Work #{work} | {activity} | person #{actor} | edition {date} | tick {start} | {end} | {state}')


def source(db, person, site, manuscript, year):
    """Source.

    Parameters: db, person, site, manuscript, year.
    """
    return db.execute("""SELECT
        m.organization,
        m.technique,
        m.written,
        t.affinity,
        t.difficulty,
        p.root,
        p.physique,
        p.comprehension,
        p.bone
    FROM manuscripts m JOIN organizations o ON o.id=m.organization
        JOIN techniques t ON t.id=m.technique
        JOIN memberships a ON a.organization=o.id AND a.person=?
        JOIN people p ON p.id=a.person
        WHERE m.id=? AND o.home=? AND o.dissolved IS NULL AND t.lost_year IS NULL
        AND p.home=o.home AND p.death IS NULL AND m.written<=? AND m.expires>=? LIMIT 1""",
                      (person, manuscript, site, year, year)).fetchone()


def eligible(details, technique):
    """Eligible.

    Parameters: details, technique.
    """
    from mandate_sim.cultivation.cultivation import compatible

    if details is None or details[1] != technique:
        return False
    _, _, _, affinity, difficulty, root, physique, comprehension, bone = details
    return compatible(root, physique, affinity) and comprehension + 25 + 8 * bone >= difficulty


def schedule(db, year, site, person, manuscript, technique):
    """Schedule.

    Parameters: db, year, site, person, manuscript, technique.
    """
    details = source(db, person, site, manuscript, year)
    if not eligible(details, technique) or not available(db, manuscript):
        return False
    if db.execute('SELECT 1 FROM knowledge WHERE person=? AND technique=?', (person, technique)).fetchone():
        return False
    organization, _, copy_year = details[:3]
    work = tasks.start(db, actor=person, site=site, activity='study manuscript', slot='instruction',
                       now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR // 4,
                       context={'manuscript': manuscript, 'technique': technique}, motive='study an accessible manuscript')
    if not work:
        return False
    db.execute("""INSERT INTO manuscript_studies(work,manuscript,organization,technique,copy_year)
        VALUES(?,?,?,?,?)""", (work, manuscript, organization, technique, copy_year))
    return True


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    from mandate_sim.cultivation.cultivation import learn

    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        manuscript,
        organization,
        technique,
        copy_year
    FROM manuscript_studies
        WHERE work=? AND closed_tick IS NULL""", (order.id,)).fetchone()
    if not row:
        return tasks.Outcome('Manuscript reservation unavailable', 'interrupted', 0)
    manuscript, organization, technique, copy_year = row
    details = source(db, order.actor, order.site, manuscript, year)
    if not eligible(details, technique) or details[:3] != (organization, technique, copy_year):
        return tasks.Outcome('Manuscript changed, expired or is no longer accessible', 'interrupted', 0)
    if not learn(db, year, order.actor, technique, manuscript=manuscript):
        return tasks.Outcome('Technique already acquired', 'interrupted', 0)
    return tasks.Outcome(f'Learned technique #{technique} from manuscript #{manuscript}')


def close(db, work, tick, status):
    """Close.

    Parameters: db, work, tick, status.
    """
    db.execute("""UPDATE manuscript_studies SET closed_tick=?,outcome=?
        WHERE work=? AND closed_tick IS NULL""", (tick, status, work))


def inspect(db, manuscript, page=1):
    """Inspect.

    Parameters: db, manuscript, page.
    """
    for work, person, technique, written, due, outcome, result in page_rows(db, """
        SELECT s.work,w.actor,s.technique,s.copy_year,w.due,s.outcome,w.result
        FROM manuscript_studies s JOIN work_orders w ON w.id=s.work
        WHERE s.manuscript=? ORDER BY s.work DESC
    """, (manuscript,), page):
        print(f'Work #{work} | student #{person} | technique #{technique} | copy dated {written} '
              f'| due {due} | {outcome or "scheduled"}' + (f' | {result}' if result else ''))
