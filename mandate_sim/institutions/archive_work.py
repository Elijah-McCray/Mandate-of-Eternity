"""Scheduled, source-checked copying of sect manuscripts into public folios."""

from mandate_sim.economy import material_holds
from mandate_sim.cultivation import manuscript_studies
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE archive_folio_copy_work(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    library INTEGER NOT NULL REFERENCES libraries(id),
    organization INTEGER NOT NULL REFERENCES organizations(id),
    manuscript INTEGER NOT NULL REFERENCES manuscripts(id),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    author INTEGER NOT NULL REFERENCES people(id),
    folio INTEGER UNIQUE REFERENCES folios(id),
    closed_tick INTEGER, result TEXT, CHECK((closed_tick IS NULL)=(result IS NULL))
);
CREATE UNIQUE INDEX active_library_folio_copy ON archive_folio_copy_work(library)
    WHERE closed_tick IS NULL;
CREATE INDEX archive_folio_copy_source ON archive_folio_copy_work(manuscript,work);
CREATE TABLE archive_copy_notices(
    work INTEGER NOT NULL REFERENCES archive_folio_copy_work(work), tick INTEGER NOT NULL,
    reason TEXT NOT NULL, interrupted INTEGER NOT NULL CHECK(interrupted IN (0,1)),
    PRIMARY KEY(work,tick)
);
"""


def commission(db, year, library, home, archivist, organization, manuscript, technique, author):
    """Commission.

    Parameters: db, year, library, home, archivist, organization, manuscript, technique, author.
    """
    if not manuscript_studies.available(db, manuscript):
        return False
    edition = db.execute('''SELECT m.written FROM manuscripts m
        JOIN organizations o ON o.id=m.organization JOIN sect_charters c ON c.organization=o.id
        JOIN people p ON p.id=m.author JOIN techniques t ON t.id=m.technique
        JOIN libraries l ON l.settlement=o.home AND l.closed IS NULL
        WHERE m.id=? AND m.organization=? AND m.technique=? AND m.author=?
          AND m.written<=? AND m.expires>=? AND o.home=? AND o.dissolved IS NULL
          AND p.death IS NULL AND p.loyalty>=50 AND t.lost_year IS NULL
          AND c.doctrine IN ('archives','outreach') AND l.id=? AND l.archivist=?''',
                         (manuscript, organization, technique, author, year, year, home, library, archivist)).fetchone()
    if edition is None:
        return False
    if db.execute('''SELECT 1 FROM archive_folio_copy_work
        WHERE library=? AND closed_tick IS NULL''', (library,)).fetchone():
        return False
    db.execute('SAVEPOINT commission_archive_copy')
    try:
        work = tasks.start(db, actor=archivist, site=home, activity='copy archive folio',
                           slot='instruction', now=scheduler.year_tick(year), duration=60,
                           context={'library': library, 'manuscript': manuscript},
                           motive='preserve an approved technique in the public archive')
        if not work:
            raise tasks.Unavailable('Archivist unavailable')
        if not material_holds.reserve(db, work, 'paper', 2):
            raise tasks.Unavailable('Copying paper unavailable')
        db.execute('''INSERT INTO archive_folio_copy_work
            (work,library,organization,manuscript,technique,author)
            VALUES(?,?,?,?,?,?)''', (work, library, organization, manuscript, technique, author))
        db.execute('INSERT INTO archive_source_dates VALUES(?,?)', (work, edition[0]))
        return True
    except tasks.Unavailable:
        db.execute('ROLLBACK TO commission_archive_copy')
        return False
    finally:
        db.execute('RELEASE commission_archive_copy')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    row = db.execute('''SELECT
        w.library,
        w.organization,
        w.manuscript,
        w.technique,
        w.author
    FROM archive_folio_copy_work w
        JOIN libraries l ON l.id=w.library
        JOIN organizations o ON o.id=w.organization
        JOIN manuscripts m ON m.id=w.manuscript AND m.organization=w.organization
        JOIN techniques t ON t.id=w.technique AND t.id=m.technique
        JOIN people p ON p.id=w.author AND p.id=m.author
        JOIN sect_charters c ON c.organization=o.id AND c.doctrine IN ('archives','outreach')
        LEFT JOIN archive_source_dates d ON d.work=w.work
        WHERE w.work=? AND w.closed_tick IS NULL AND l.closed IS NULL
          AND o.home=l.settlement AND (d.work IS NULL OR d.written=m.written)
          AND l.settlement=? AND l.archivist=?
          AND o.dissolved IS NULL AND p.death IS NULL
          AND p.loyalty>=50 AND t.lost_year IS NULL''', (order.id, order.site, order.actor)).fetchone()
    if row is None:
        return tasks.Outcome('Archive, source, author, or sponsoring sect unavailable', 'interrupted', 0)
    library, organization, manuscript, technique, author = row
    year = order.due // scheduler.DAYS_PER_YEAR
    valid = db.execute('SELECT expires FROM manuscripts WHERE id=?', (manuscript,)).fetchone()
    if valid is None or valid[0] < year:
        return tasks.Outcome('Source manuscript expired before copying', 'interrupted', 0)
    if db.execute('''SELECT 1 FROM folios WHERE library=? AND technique=?
        AND expires>=? AND condition>0''', (library, technique, year + 8)).fetchone():
        return tasks.Outcome('Archive already has a durable usable copy', 'interrupted', 0)
    folio = db.execute('''INSERT INTO folios
        (library,technique,source_manuscript,copied,expires,condition)
        VALUES(?,?,?,?,?,100)''', (library, technique, manuscript, year, year + 34)).lastrowid
    db.execute('UPDATE archive_folio_copy_work SET folio=? WHERE work=?', (folio, order.id))
    from mandate_sim.cultivation import manuscript_writing
    manuscript_writing.cite_folio(db, folio, manuscript)
    record(db, year, 'public_folio_copied', order.actor,
           f'Work #{order.id} copied technique #{technique} from manuscript #{manuscript} '
           f'as folio #{folio} with approval from author #{author}')
    return tasks.Outcome(f'Public archive folio #{folio} completed')


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    if not db.execute('''SELECT 1 FROM archive_folio_copy_work
        WHERE work=? AND closed_tick IS NULL''', (order.id,)).fetchone():
        return
    material_holds.settle(db, order.id, tick, consume=status == 'completed')
    db.execute('UPDATE archive_folio_copy_work SET closed_tick=?,result=? WHERE work=?',
               (tick, status, order.id))


def interrupt_library(db, library, year, reason):
    """Interrupt library.

    Parameters: db, library, year, reason.
    """
    tick = scheduler.year_tick(year)
    rows = db.execute('''SELECT work FROM archive_folio_copy_work
        WHERE library=? AND closed_tick IS NULL ORDER BY work''', (library,)).fetchall()
    for work, in rows:
        order = tasks.lookup(db, work)
        interrupted = int(bool(order and tasks.interrupt(db, order, tick, reason)))
        db.execute('INSERT OR IGNORE INTO archive_copy_notices VALUES(?,?,?,?)',
                   (work, tick, reason, interrupted))
    return sum(1 for _ in rows)


def reconcile_sources(db, year):
    """Reconcile sources.

    Parameters: db, year.
    """
    tick = scheduler.year_tick(year)
    rows = db.execute('''SELECT w.work,
            CASE
              WHEN l.closed IS NOT NULL THEN 'public archive closed'
              WHEN l.archivist<>o.actor THEN 'archive stewardship changed'
              WHEN s.dissolved IS NOT NULL THEN 'source organization dissolved'
              WHEN m.id IS NULL OR m.expires<? THEN 'source manuscript unavailable'
              WHEN t.lost_year IS NOT NULL THEN 'source technique was lost'
              WHEN p.death IS NOT NULL THEN 'author unavailable'
              WHEN p.loyalty<50 THEN 'author consent withdrawn'
            END AS reason
        FROM archive_folio_copy_work w JOIN work_orders o ON o.id=w.work
        JOIN libraries l ON l.id=w.library JOIN organizations s ON s.id=w.organization
        LEFT JOIN manuscripts m ON m.id=w.manuscript AND m.organization=w.organization
        LEFT JOIN techniques t ON t.id=w.technique LEFT JOIN people p ON p.id=w.author
        WHERE w.closed_tick IS NULL AND o.status='active' AND (
          l.closed IS NOT NULL OR l.archivist<>o.actor OR s.dissolved IS NOT NULL
          OR m.id IS NULL OR m.expires<? OR t.lost_year IS NOT NULL
          OR p.death IS NOT NULL OR p.loyalty<50)
        ORDER BY w.work''', (year, year)).fetchall()
    for work, reason in rows:
        order = tasks.lookup(db, work)
        interrupted = int(bool(order and tasks.interrupt(db, order, tick, reason)))
        db.execute('INSERT OR IGNORE INTO archive_copy_notices VALUES(?,?,?,?)',
                   (work, tick, reason, interrupted))
    return len(rows)


def inspect(db, library, page=1):
    """Inspect.

    Parameters: db, library, page.
    """
    for work, organization, manuscript, technique, author, archivist, folio, state, start, due in page_rows(db, """
        SELECT a.work,a.organization,a.manuscript,a.technique,a.author,w.actor,a.folio,
               w.status,w.started,w.due FROM archive_folio_copy_work a
        JOIN work_orders w ON w.id=a.work WHERE a.library=? ORDER BY a.work DESC
    """, (library,), page):
        print(f'Work #{work} | archivist #{archivist} | manuscript #{manuscript} '
              f'| technique #{technique} | {state}')
        print(f'  Sect #{organization} | author #{author} | folio {folio or "-"} | ticks {start}-{due}')
        for material, quantity, consumed, settled in db.execute('''SELECT
            material,
            quantity,
            consumed,
            settled_tick
        FROM work_material_holds WHERE work=? ORDER BY material''', (work,)):
            custody = 'held' if settled is None else f'used {consumed}, returned {quantity-consumed}'
            print(f'  {material} x{quantity} | {custody}')
        for tick, reason, interrupted in db.execute('''SELECT
            tick,
            reason,
            interrupted
        FROM archive_copy_notices WHERE work=? ORDER BY tick DESC''', (work,)):
            print(
                f'  Notice at {tick} | {reason} | {"interrupted" if interrupted else "already closed"}')
