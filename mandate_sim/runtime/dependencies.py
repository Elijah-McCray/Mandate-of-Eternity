"""Versioned notifications for work affected by changed authoritative state."""

from mandate_sim.runtime import scheduler, tasks

SCOPES = ('person', 'curriculum', 'settlement', 'facility', 'custody')

SCHEMA = """
CREATE TABLE dependency_versions(
    scope TEXT NOT NULL CHECK(scope IN ('person','curriculum','settlement','facility','custody')),
    entity INTEGER NOT NULL, version INTEGER NOT NULL CHECK(version>0),
    PRIMARY KEY(scope,entity)
);
CREATE TABLE dependency_notices(
    scope TEXT NOT NULL, entity INTEGER NOT NULL, version INTEGER NOT NULL,
    event INTEGER NOT NULL UNIQUE REFERENCES scheduled_events(id), reason TEXT NOT NULL,
    affected INTEGER, PRIMARY KEY(scope,entity,version),
    FOREIGN KEY(scope,entity) REFERENCES dependency_versions(scope,entity)
);
CREATE INDEX teaching_dependency ON teaching_sessions(curriculum,work);
"""


def upgrade_scopes(db):
    """Upgrade scopes.

    Parameters: db.
    """
    row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='dependency_versions'"
    ).fetchone()
    if not row or "'settlement'" in (row[0] or ''):
        return
    db.execute('PRAGMA legacy_alter_table=ON')
    db.execute('PRAGMA foreign_keys=OFF')
    try:
        db.execute("""CREATE TABLE dependency_versions_new(
            scope TEXT NOT NULL CHECK(scope IN ('person','curriculum','settlement','facility','custody')),
            entity INTEGER NOT NULL, version INTEGER NOT NULL CHECK(version>0),
            PRIMARY KEY(scope,entity)
        )""")
        db.execute('INSERT INTO dependency_versions_new SELECT scope,entity,version FROM dependency_versions')
        db.execute('DROP TABLE dependency_versions')
        db.execute('ALTER TABLE dependency_versions_new RENAME TO dependency_versions')
    finally:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA legacy_alter_table=OFF')


def publish(db, scope, entity, tick, reason):
    """Publish.

    Parameters: db, scope, entity, tick, reason.
    """
    if scope not in SCOPES or entity < 1:
        raise ValueError('Invalid dependency scope')
    if scope not in ('person', 'curriculum'):
        upgrade_scopes(db)
    version = db.execute("""INSERT INTO dependency_versions VALUES(?,?,1)
        ON CONFLICT(scope,entity) DO UPDATE SET version=version+1 RETURNING version""",
                         (scope, entity)).fetchone()[0]
    event = scheduler.schedule(db, due_tick=tick, created_tick=tick, phase=25,
                               kind='dependency_changed', subject_type=scope, subject_id=entity,
                               payload={'version': version}, dedupe_key=f'dependency:{scope}:{entity}:{version}')
    db.execute('INSERT INTO dependency_notices VALUES(?,?,?,?,?,NULL)',
               (scope, entity, version, event, reason))
    return event


def notify(db, event):
    """Notify.

    Parameters: db, event.
    """
    scope, entity, version = event.subject_type, event.subject_id, event.payload['version']
    notice = db.execute("""SELECT
        reason,
        affected
    FROM dependency_notices
        WHERE scope=? AND entity=? AND version=? AND event=?""",
                        (scope, entity, version, event.id)).fetchone()
    if not notice or notice[1] is not None:
        return
    reason = notice[0]
    if scope == 'person':
        rows = db.execute("""SELECT DISTINCT w.id FROM practice_reservations r
            JOIN work_orders w ON w.id=r.owner_id
            WHERE r.person=? AND r.owner_type='work' AND r.released IS NULL
              AND w.status='active'
            UNION SELECT w.work FROM artifact_commission_work w JOIN work_orders o ON o.id=w.work
              WHERE w.beneficiary=? AND w.closed_tick IS NULL AND o.status='active'
            UNION SELECT w.work FROM archive_folio_copy_work w JOIN work_orders o ON o.id=w.work
              WHERE w.author=? AND w.closed_tick IS NULL AND o.status='active'
                AND ?='worker died'
            ORDER BY 1""", (entity, entity, entity, reason)).fetchall()
    elif scope == 'curriculum':
        if reason == 'school curriculum retired':
            rows = db.execute("""SELECT q.work FROM school_tutoring q
                JOIN pupil_curricula pc ON pc.person=q.pupil AND pc.enrollment=q.enrollment
                JOIN school_curricula sc ON sc.id=pc.curriculum
                JOIN work_orders w ON w.id=q.work
                WHERE pc.curriculum=? AND sc.retired IS NOT NULL
                  AND q.closed IS NULL AND w.status='active'
                ORDER BY q.work""", (entity,)).fetchall() if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='school_tutoring'"
            ).fetchone() and db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='pupil_curricula'"
            ).fetchone() else []
        else:
            rows = db.execute("""SELECT w.id FROM teaching_sessions s JOIN work_orders w ON w.id=s.work
                JOIN curricula c ON c.id=s.curriculum WHERE s.curriculum=? AND c.retired IS NOT NULL
                AND w.status='active' ORDER BY w.id""", (entity,)).fetchall()
    elif scope == 'settlement':
        rows = db.execute("""SELECT id FROM work_orders WHERE site=? AND status='active'
            ORDER BY id""", (entity,)).fetchall()
    elif scope == 'facility':
        seen_works = {r[0] for r in db.execute("""SELECT id FROM work_orders WHERE status='active'
            AND (context LIKE ? OR context LIKE ?) ORDER BY id""",
                                               (f'%"facility": {entity}%', f'%"facility":{entity}%')).fetchall()}
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='school_tutoring'").fetchone():
            cols = {r[1] for r in db.execute('PRAGMA table_info(school_tutoring)')}
            if 'facility' in cols:
                seen_works.update(r[0] for r in db.execute("""SELECT q.work FROM school_tutoring q
                    JOIN work_orders w ON w.id=q.work
                    WHERE q.facility=? AND q.closed IS NULL AND w.status='active'""",
                                                           (entity,)).fetchall())
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='spiritual_appointments'").fetchone():
            seen_works.update(r[0] for r in db.execute("""SELECT a.work FROM spiritual_appointments a
                JOIN work_orders w ON w.id=a.work
                WHERE a.facility=? AND a.closed IS NULL AND w.status='active'""",
                                                       (entity,)).fetchall())
        rows = [(work_id,) for work_id in sorted(seen_works)]
    elif scope == 'custody':
        rows = db.execute("""SELECT id FROM work_orders WHERE status='active'
            AND (context LIKE ? OR context LIKE ? OR context LIKE ? OR context LIKE ?) ORDER BY id""",
                          (f'%"custody": {entity}%', f'%"custody":{entity}%',
                           f'%"hold": {entity}%', f'%"hold":{entity}%')).fetchall()
    else:
        raise ValueError('Unknown dependency scope')
    affected = 0
    for work, in rows:
        order = tasks.lookup(db, work)
        if order and (scope != 'person' or tasks.obstacle(db, entity, order.site)):
            if scope == 'person' and entity != order.actor and order.activity in ('give lecture', 'guided practice'):
                from mandate_sim.cultivation import group_practice

                if group_practice.depart(db, order, entity, event.due_tick, reason):
                    affected += 1
                    continue
            affected += int(tasks.interrupt(db, order, event.due_tick, reason))
    db.execute('UPDATE dependency_notices SET affected=? WHERE event=?', (affected, event.id))


def inspect(db, entity, page=1):
    """Inspect.

    Parameters: db, entity, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for scope, version, reason, event, affected in db.execute("""SELECT
        scope,
        version,
        reason,
        event,
        affected
    FROM dependency_notices WHERE entity=? ORDER BY event DESC LIMIT 15 OFFSET ?""",
                                                              (entity, (page - 1) * 15)):
        print(f'{scope} #{entity} v{version} | event #{event} | {reason}'
              f' | affected {affected if affected is not None else "pending"}')
