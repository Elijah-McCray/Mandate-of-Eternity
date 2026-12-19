"""Release outstanding institutional commissions when their sponsor dissolves."""

from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows


SCHEMA = """
CREATE TABLE institution_work_notices(
    event INTEGER PRIMARY KEY REFERENCES scheduled_events(id),
    organization INTEGER NOT NULL REFERENCES organizations(id),
    work INTEGER NOT NULL REFERENCES work_orders(id), version INTEGER NOT NULL CHECK(version>0),
    source INTEGER NOT NULL REFERENCES events(id), result TEXT,
    UNIQUE(organization,work,version,source)
);
CREATE INDEX institution_work_notice_history ON institution_work_notices(organization,event DESC);
"""


def publish(db, organization, year, source):
    """Publish.

    Parameters: db, organization, year, source.
    """
    work = db.execute('''SELECT work FROM formation_build_work WHERE sect=? AND closed_tick IS NULL
        UNION SELECT w.work FROM formation_repair_work w JOIN formations f ON f.id=w.formation
            WHERE f.sect=? AND w.closed_tick IS NULL
        UNION SELECT work FROM talisman_inscription_work WHERE sect=? AND closed_tick IS NULL
        UNION SELECT work FROM artifact_commission_work WHERE sect=? AND closed_tick IS NULL
        UNION SELECT work FROM alchemy_brew_work WHERE sect=? AND closed_tick IS NULL
        UNION SELECT work FROM archive_folio_copy_work WHERE organization=? AND closed_tick IS NULL
        UNION SELECT work FROM manuscript_studies WHERE organization=? AND closed_tick IS NULL
        UNION SELECT r.work FROM technique_replications r JOIN manuscripts m ON m.id=r.manuscript
            WHERE m.organization=? AND r.closed_tick IS NULL
        UNION SELECT work FROM manuscript_writing WHERE organization=? AND closed_tick IS NULL
        UNION SELECT work FROM practice_groups WHERE organization=? AND closed IS NULL
        UNION SELECT t.work FROM teaching_sessions t JOIN curricula c ON c.id=t.curriculum
            WHERE c.sect=? AND t.settled IS NULL
        ORDER BY 1''', (organization,) * 11).fetchall()
    tick = scheduler.year_tick(year)
    for identity, in work:
        order = tasks.lookup(db, identity)
        if order is None:
            continue
        event = scheduler.schedule(db, due_tick=tick, created_tick=tick, phase=25,
                                   kind='work_sponsor_unavailable', subject_type='work', subject_id=identity,
                                   dedupe_key=f'sponsor-work:{organization}:{identity}:{order.version}:{source}')
        db.execute('INSERT OR IGNORE INTO institution_work_notices VALUES(?,?,?,?,?,NULL)',
                   (event, organization, identity, order.version, source))


def notify(db, event):
    """Notify.

    Parameters: db, event.
    """
    row = db.execute('''SELECT
        n.organization,
        n.work,
        n.version,
        n.source,
        o.dissolved
    FROM institution_work_notices n JOIN organizations o ON o.id=n.organization
        WHERE n.event=? AND n.result IS NULL''', (event.id,)).fetchone()
    if row is None:
        return
    organization, work, version, source, dissolved = row
    order = tasks.lookup(db, work)
    result = 'work already changed'
    if order is not None and order.version == version:
        if dissolved is None:
            result = 'sponsor available'
        elif tasks.interrupt(db, order, event.due_tick,
                             f'Sponsor #{organization} dissolved at event #{source}'):
            result = 'work interrupted and escrow settled'
    db.execute('UPDATE institution_work_notices SET result=? WHERE event=?', (result, event.id))


def inspect(db, organization, page=1):
    """Inspect.

    Parameters: db, organization, page.
    """
    for event, work, source, result in page_rows(db, """SELECT event,work,source,result
        FROM institution_work_notices WHERE organization=? ORDER BY event DESC""", (organization,), page):
        print(f'Notice #{event} | work #{work} | source #{source} | {result or "pending"}')
