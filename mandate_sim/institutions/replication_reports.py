"""Create physical archive annotations from reviewed replication evidence."""

from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import labor_capacity
from mandate_sim.runtime import tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE replication_reports(
    project INTEGER PRIMARY KEY REFERENCES research_projects(id),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    folio INTEGER NOT NULL REFERENCES folios(id), archivist INTEGER NOT NULL REFERENCES people(id),
    published INTEGER NOT NULL, attempts INTEGER NOT NULL CHECK(attempts>0),
    positive INTEGER NOT NULL CHECK(positive BETWEEN 0 AND attempts),
    verdict TEXT NOT NULL CHECK(verdict IN ('reproduced','mixed','not reproduced','limited evidence')),
    event INTEGER NOT NULL REFERENCES events(id)
);
CREATE INDEX replication_report_folio ON replication_reports(folio,published);
CREATE TABLE replication_report_readings(
    project INTEGER NOT NULL REFERENCES replication_reports(project),
    person INTEGER NOT NULL REFERENCES people(id),
    booking INTEGER NOT NULL REFERENCES archive_bookings(id),
    year INTEGER NOT NULL, PRIMARY KEY(project,person)
);
"""


def publish(db, year):
    """Publish.

    Parameters: db, year.
    """
    projects = db.execute("""SELECT p.id,p.site,p.target,p.state,count(e.id),
        sum(CASE WHEN r.observed_gain>0 THEN 1 ELSE 0 END)
        FROM research_projects p JOIN research_evidence e ON e.project=p.id
        JOIN technique_replications r ON r.work=e.source_id AND r.project=p.id
        WHERE p.kind='technique' AND p.state IN ('completed','stalled') AND p.closed<=?
          AND e.source_type='technique replication' AND r.roll IS NOT NULL
          AND NOT EXISTS(SELECT 1 FROM replication_reports b WHERE b.project=p.id)
        GROUP BY p.id ORDER BY p.site,p.closed,p.id""", (year,)).fetchall()
    served = set()
    for project, site, technique, state, attempts, positive in projects:
        if site in served:
            continue
        vessel = db.execute("""SELECT
            f.id,
            l.archivist
        FROM shelved_folios f JOIN libraries l ON l.id=f.library
            JOIN people p ON p.id=l.archivist JOIN settlements s ON s.id=l.settlement
            WHERE l.settlement=? AND l.closed IS NULL AND p.death IS NULL AND p.home=l.settlement
              AND s.shortage=0 AND f.technique=? AND f.expires>? AND f.condition>=25
            ORDER BY f.condition DESC,f.expires DESC,f.id LIMIT 1""", (site, technique, year)).fetchone()
        if vessel is None:
            continue
        folio, archivist = vessel
        if (tasks.obstacle(db, archivist, site) or
                not labor_capacity.service_slots(db, year, [archivist], 'archive services', 4) or
                not adjust(db, site, 'paper', -1)):
            continue
        labor_capacity.record_service(
            db, year, archivist, 'archive services', 'replication report', project)
        if state == 'stalled' or attempts < 2:
            verdict = 'limited evidence'
        elif positive == attempts:
            verdict = 'reproduced'
        elif positive == 0:
            verdict = 'not reproduced'
        else:
            verdict = 'mixed'
        event = record(db, year, 'replication_report_published', archivist,
                       f'Project #{project}: {positive}/{attempts} positive trials; report in folio #{folio}')
        db.execute('INSERT INTO replication_reports VALUES(?,?,?,?,?,?,?,?,?)',
                   (project, technique, folio, archivist, year, attempts, positive, verdict, event))
        served.add(site)


def unread(db, folio, person, year):
    """Unread.

    Parameters: db, folio, person, year.
    """
    return db.execute("""SELECT r.project FROM replication_reports r
        WHERE r.folio=? AND r.published<=?
          AND NOT EXISTS(SELECT 1 FROM replication_report_readings c WHERE c.project=r.project AND c.person=?)
        ORDER BY r.published,r.project""", (folio, year, person)).fetchall()


def read(db, booking, folio, person, year):
    """Read.

    Parameters: db, booking, folio, person, year.
    """
    ready = db.execute("""SELECT 1 FROM archive_bookings WHERE id=? AND folio=? AND person=?
        AND service='reading' AND service_year=? AND state='admitted'""", (booking, folio, person, year)).fetchone()
    if ready is None:
        return 0
    reports = unread(db, folio, person, year)
    db.executemany('INSERT INTO replication_report_readings VALUES(?,?,?,?)',
                   ((project, person, booking, year) for project, in reports))
    return len(reports)


def inspect(db, technique, page=1):
    """Inspect.

    Parameters: db, technique, page.
    """
    for project, folio, archive, year, attempts, positive, verdict, event in page_rows(db, """
        SELECT r.project,r.folio,f.library,r.published,r.attempts,r.positive,r.verdict,r.event
        FROM replication_reports r JOIN folios f ON f.id=r.folio
        WHERE r.technique=? ORDER BY r.published DESC,r.project DESC
    """, (technique,), page):
        print(f'{year} | project #{project} | {verdict}, {positive}/{attempts} positive | '
              f'folio #{folio} in archive #{archive} | publication event #{event}')
