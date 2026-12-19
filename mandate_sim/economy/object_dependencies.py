"""Interrupt scheduled work when a required ordinary object becomes unavailable."""

from mandate_sim.runtime import scheduler, tasks


SCHEMA = """
CREATE INDEX reconstruction_first_object ON craft_reconstructions(first_object) WHERE closed IS NULL;
CREATE INDEX reconstruction_second_object ON craft_reconstructions(second_object) WHERE closed IS NULL;
CREATE TABLE object_work_notices(
    notice INTEGER PRIMARY KEY REFERENCES scheduled_events(id),
    object INTEGER NOT NULL REFERENCES ordinary_objects(id),
    work INTEGER NOT NULL REFERENCES work_orders(id),
    version INTEGER NOT NULL, source INTEGER NOT NULL REFERENCES events(id),
    result TEXT, UNIQUE(object,work,version,source)
);
CREATE INDEX object_notice_history ON object_work_notices(object,notice DESC);
"""


def publish(db, obj, year, source, *, repair, reconstruction):
    """Publish.

    Parameters: db, obj, year, source, repair, reconstruction.
    """
    work = db.execute("""
        SELECT r.work FROM household_repairs r WHERE ? AND r.object=? AND r.closed IS NULL
        UNION
        SELECT r.work FROM craft_reconstructions r WHERE ? AND r.first_object=? AND r.closed IS NULL
        UNION
        SELECT r.work FROM craft_reconstructions r WHERE ? AND r.second_object=? AND r.closed IS NULL
        ORDER BY 1
    """, (repair, obj, reconstruction, obj, reconstruction, obj)).fetchall()
    tick = scheduler.year_tick(year)
    for identity, in work:
        order = tasks.lookup(db, identity)
        if order is None:
            continue
        notice = scheduler.schedule(db, due_tick=tick, created_tick=tick, phase=25,
                                    kind='work_object_unavailable', subject_type='work', subject_id=identity,
                                    dedupe_key=f'object-work:{obj}:{identity}:{order.version}:{source}')
        db.execute('INSERT OR IGNORE INTO object_work_notices VALUES(?,?,?,?,?,NULL)',
                   (notice, obj, identity, order.version, source))


def notify(db, event):
    """Notify.

    Parameters: db, event.
    """
    row = db.execute("""SELECT
        object,
        work,
        version,
        source
    FROM object_work_notices
        WHERE notice=? AND result IS NULL""", (event.id,)).fetchone()
    if row is None:
        return
    obj, work, version, source = row
    order = tasks.lookup(db, work)
    result = 'work already changed'
    if order is not None and order.version == version:
        if tasks.interrupt(db, order, event.due_tick, f'Object #{obj} unavailable after event #{source}'):
            result = 'work interrupted'
    db.execute('UPDATE object_work_notices SET result=? WHERE notice=?', (result, event.id))


def inspect(db, obj, page=1):
    """Inspect.

    Parameters: db, obj, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for notice, work, source, result in db.execute("""SELECT
        notice,
        work,
        source,
        result
    FROM object_work_notices
        WHERE object=? ORDER BY notice DESC LIMIT 15 OFFSET ?""", (obj, (page - 1) * 15)):
        print(f'Notice #{notice} | work #{work} | source event #{source} | {result or "pending"}')
