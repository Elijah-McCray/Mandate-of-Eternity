"""Versioned notifications for work affected by changed authoritative state."""

from mandate_sim.runtime import scheduler, tasks

SCHEMA = """
CREATE TABLE dependency_versions(
    scope TEXT NOT NULL CHECK(scope IN ('person','curriculum')),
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


def publish(db, scope, entity, tick, reason):
    if scope not in ('person','curriculum') or entity<1:
        raise ValueError('Invalid dependency scope')
    version=db.execute("""INSERT INTO dependency_versions VALUES(?,?,1)
        ON CONFLICT(scope,entity) DO UPDATE SET version=version+1 RETURNING version""",
        (scope,entity)).fetchone()[0]
    event=scheduler.schedule(db,due_tick=tick,created_tick=tick,phase=25,
        kind='dependency_changed',subject_type=scope,subject_id=entity,
        payload={'version':version},dedupe_key=f'dependency:{scope}:{entity}:{version}')
    db.execute('INSERT INTO dependency_notices VALUES(?,?,?,?,?,NULL)',
               (scope,entity,version,event,reason))
    return event


def notify(db, event):
    scope,entity,version=event.subject_type,event.subject_id,event.payload['version']
    notice=db.execute("""SELECT reason,affected FROM dependency_notices
        WHERE scope=? AND entity=? AND version=? AND event=?""",
        (scope,entity,version,event.id)).fetchone()
    if not notice or notice[1] is not None:
        return
    reason=notice[0]
    if scope=='person':
        rows=db.execute("""SELECT DISTINCT w.id FROM practice_reservations r
            JOIN work_orders w ON w.id=r.owner_id
            WHERE r.person=? AND r.owner_type='work' AND r.released IS NULL
              AND w.status='active'
            UNION SELECT w.work FROM artifact_commission_work w JOIN work_orders o ON o.id=w.work
              WHERE w.beneficiary=? AND w.closed_tick IS NULL AND o.status='active'
            UNION SELECT w.work FROM archive_folio_copy_work w JOIN work_orders o ON o.id=w.work
              WHERE w.author=? AND w.closed_tick IS NULL AND o.status='active'
                AND ?='worker died'
            ORDER BY 1""",(entity,entity,entity,reason)).fetchall()
    elif scope=='curriculum':
        rows=db.execute("""SELECT w.id FROM teaching_sessions s JOIN work_orders w ON w.id=s.work
            JOIN curricula c ON c.id=s.curriculum WHERE s.curriculum=? AND c.retired IS NOT NULL
            AND w.status='active' ORDER BY w.id""",(entity,)).fetchall()
    else:
        raise ValueError('Unknown dependency scope')
    affected=0
    for work, in rows:
        order=tasks.lookup(db,work)
        if order and (scope=='curriculum' or tasks.obstacle(db,entity,order.site)):
            if scope=='person' and entity!=order.actor and order.activity in ('give lecture','guided practice'):
                from mandate_sim.cultivation import group_practice

                if group_practice.depart(db,order,entity,event.due_tick,reason):
                    affected+=1
                    continue
            affected+=int(tasks.interrupt(db,order,event.due_tick,reason))
    db.execute('UPDATE dependency_notices SET affected=? WHERE event=?',(affected,event.id))


def inspect(db, entity, page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    for scope,version,reason,event,affected in db.execute("""SELECT scope,version,reason,event,affected
        FROM dependency_notices WHERE entity=? ORDER BY event DESC LIMIT 15 OFFSET ?""",
        (entity,(page-1)*15)):
        print(f'{scope} #{entity} v{version} | event #{event} | {reason}'
              f' | affected {affected if affected is not None else "pending"}')
