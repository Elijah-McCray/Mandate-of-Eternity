"""Versioned notifications for work affected by changed authoritative state.

The notification itself is authoritative evidence, rather than a hint for an
observer.  Every consumer outcome is retained with the input version and the
actual work transition it caused.  This lets a later archive distinguish a
cancelled lesson from knowledge already learned at an earlier lesson.
"""

import json

from mandate_sim.runtime import scheduler, tasks

SCOPES = ('person', 'curriculum', 'settlement', 'facility', 'custody',
          'material', 'knowledge', 'law', 'family')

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

# Kept separately so established saves which already have
# ``dependency_notifications`` acquire the evidence tables additively.
AUDIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS dependency_change_records(
    id INTEGER PRIMARY KEY,
    scope TEXT NOT NULL,
    entity INTEGER NOT NULL,
    prior_version INTEGER NOT NULL CHECK(prior_version>=0),
    current_version INTEGER NOT NULL CHECK(current_version>prior_version),
    causal_event INTEGER NOT NULL UNIQUE REFERENCES scheduled_events(id),
    changed_tick INTEGER NOT NULL CHECK(changed_tick>=0),
    reason TEXT NOT NULL,
    inputs TEXT NOT NULL,
    outputs TEXT NOT NULL,
    UNIQUE(scope,entity,current_version)
);
CREATE INDEX dependency_changes_entity ON dependency_change_records(scope,entity,current_version DESC);
CREATE TABLE IF NOT EXISTS dependency_consumer_outcomes(
    id INTEGER PRIMARY KEY,
    change_record INTEGER NOT NULL REFERENCES dependency_change_records(id),
    work INTEGER NOT NULL REFERENCES work_orders(id),
    work_version INTEGER NOT NULL CHECK(work_version>0),
    affected_actor INTEGER NOT NULL REFERENCES people(id),
    prior_state TEXT NOT NULL,
    current_state TEXT NOT NULL,
    disposition TEXT NOT NULL CHECK(disposition IN ('interrupted','participant_departed','unchanged')),
    output_detail TEXT NOT NULL,
    recorded_tick INTEGER NOT NULL CHECK(recorded_tick>=0),
    UNIQUE(change_record,work,work_version,affected_actor,disposition)
);
CREATE INDEX dependency_outcomes_work ON dependency_consumer_outcomes(work,recorded_tick DESC);
"""


def upgrade_scopes(db):
    """Upgrade scopes.

    Parameters: db.
    """
    row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='dependency_versions'"
    ).fetchone()
    # SQLite cannot extend a CHECK constraint.  Rebuild only worlds whose
    # earlier feature schema lacks at least one current scope.
    if not row or all(repr(scope) in (row[0] or '') for scope in SCOPES):
        return
    db.execute('PRAGMA legacy_alter_table=ON')
    db.execute('PRAGMA foreign_keys=OFF')
    try:
        quoted = ','.join(repr(scope) for scope in SCOPES)
        db.execute(f"""CREATE TABLE dependency_versions_new(
            scope TEXT NOT NULL CHECK(scope IN ({quoted})),
            entity INTEGER NOT NULL, version INTEGER NOT NULL CHECK(version>0),
            PRIMARY KEY(scope,entity)
        )""")
        db.execute('INSERT INTO dependency_versions_new SELECT scope,entity,version FROM dependency_versions')
        db.execute('DROP TABLE dependency_versions')
        db.execute('ALTER TABLE dependency_versions_new RENAME TO dependency_versions')
    finally:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA legacy_alter_table=OFF')


def publish(db, scope, entity, tick, reason, *, inputs=None, outputs=None):
    """Publish.

    Parameters: db, scope, entity, tick, reason.
    """
    if scope not in SCOPES or entity < 1:
        raise ValueError('Invalid dependency scope')
    upgrade_scopes(db)
    previous = db.execute('SELECT version FROM dependency_versions WHERE scope=? AND entity=?',
                          (scope, entity)).fetchone()
    prior_version = previous[0] if previous else 0
    version = db.execute("""INSERT INTO dependency_versions VALUES(?,?,1)
        ON CONFLICT(scope,entity) DO UPDATE SET version=version+1 RETURNING version""",
                         (scope, entity)).fetchone()[0]
    event = scheduler.schedule(db, due_tick=tick, created_tick=tick, phase=25,
                               kind='dependency_changed', subject_type=scope, subject_id=entity,
                               payload={'version': version}, dedupe_key=f'dependency:{scope}:{entity}:{version}')
    db.execute('INSERT INTO dependency_notices VALUES(?,?,?,?,?,NULL)',
               (scope, entity, version, event, reason))
    db.execute('''INSERT OR IGNORE INTO dependency_change_records
                  (scope,entity,prior_version,current_version,causal_event,changed_tick,
                   reason,inputs,outputs)
                  VALUES(?,?,?,?,?,?,?,?,?)''',
               (scope, entity, prior_version, version, event, tick, reason,
                json.dumps(inputs or {'scope': scope, 'entity': entity}, sort_keys=True),
                json.dumps(outputs or {'dependency_version': version}, sort_keys=True)))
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
    elif scope in ('material', 'knowledge', 'law', 'family'):
        # Work contracts retain their domain references in canonical JSON.  A
        # changed input only wakes work that explicitly declared it; this is
        # deliberately not a global annual rescan.
        aliases = {
            'material': ('material', 'material_lot', 'lot', 'ingredient'),
            'knowledge': ('technique', 'knowledge', 'method', 'curriculum'),
            'law': ('law', 'codex', 'permit', 'license'),
            'family': ('household', 'family', 'ward', 'dependent'),
        }[scope]
        clauses = ' OR '.join('(context LIKE ? OR context LIKE ?)' for _ in aliases)
        values = []
        for key in aliases:
            values.extend((f'%"{key}": {entity}%', f'%"{key}":{entity}%'))
        rows = db.execute(f'''SELECT id FROM work_orders WHERE status='active'
                              AND ({clauses}) ORDER BY id''', values).fetchall()
    else:
        raise ValueError('Unknown dependency scope')
    affected = 0
    change = db.execute('''SELECT id FROM dependency_change_records
                           WHERE scope=? AND entity=? AND current_version=?''',
                        (scope, entity, version)).fetchone()
    for work, in rows:
        order = tasks.lookup(db, work)
        if order and (scope != 'person' or tasks.obstacle(db, entity, order.site)):
            if scope == 'person' and entity != order.actor and order.activity in ('give lecture', 'guided practice'):
                from mandate_sim.cultivation import group_practice

                if group_practice.depart(db, order, entity, event.due_tick, reason):
                    affected += 1
                    _record_outcome(db, change, order, entity, 'active', 'active',
                                    'participant_departed', reason, event.due_tick)
                    continue
            interrupted = tasks.interrupt(db, order, event.due_tick, reason)
            affected += int(interrupted)
            _record_outcome(db, change, order, order.actor, 'active',
                            'interrupted' if interrupted else 'active',
                            'interrupted' if interrupted else 'unchanged', reason, event.due_tick)
    db.execute('UPDATE dependency_notices SET affected=? WHERE event=?', (affected, event.id))


def _record_outcome(db, change, order, actor, prior, current, disposition, detail, tick):
    """Retain the exact consumer result of one authoritative change."""
    if change is None:
        return
    db.execute('''INSERT OR IGNORE INTO dependency_consumer_outcomes
                  (change_record,work,work_version,affected_actor,prior_state,current_state,
                   disposition,output_detail,recorded_tick)
                  VALUES(?,?,?,?,?,?,?,?,?)''',
               (change[0], order.id, order.version, actor, prior, current,
                disposition, detail, tick))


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


def inspect_outcomes(db, page=1):
    """Show causal inputs, state transitions, and affected actors."""
    from mandate_sim.runtime.registry import page_rows
    for identity, scope, entity, prior, current, event, reason, work, actor, before, after, disposition in page_rows(
            db, '''SELECT c.id,c.scope,c.entity,c.prior_version,c.current_version,c.causal_event,c.reason,
                         o.work,o.affected_actor,o.prior_state,o.current_state,o.disposition
                    FROM dependency_change_records c
                    LEFT JOIN dependency_consumer_outcomes o ON o.change_record=c.id
                    ORDER BY c.id DESC,o.id DESC''', (), page):
        target = f'work #{work} actor #{actor}: {before}->{after} ({disposition})' if work else 'no active consumer'
        print(f'Change #{identity} {scope} #{entity} v{prior}->{current} event #{event} | {reason} | {target}')
