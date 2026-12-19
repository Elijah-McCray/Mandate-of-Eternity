"""Record actual civic facility changes and their documented causes."""

from mandate_sim.world import provenance
from mandate_sim.runtime import scheduler, tasks

SCHEMA = """
CREATE TABLE facility_changes(
    id INTEGER PRIMARY KEY, facility INTEGER NOT NULL REFERENCES civic_facilities(id),
    year INTEGER NOT NULL, before INTEGER NOT NULL CHECK(before BETWEEN 0 AND 100),
    after INTEGER NOT NULL CHECK(after BETWEEN 0 AND 100), reason TEXT NOT NULL,
    event INTEGER NOT NULL UNIQUE REFERENCES events(id), CHECK(before<>after)
);
CREATE INDEX facility_change_history ON facility_changes(facility,id DESC);
CREATE TABLE facility_service_events(
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    event INTEGER NOT NULL UNIQUE REFERENCES events(id), PRIMARY KEY(facility,year)
);
"""


def change(db, facility, year, after, reason, causes=(), tick=None):
    """Change.

    Parameters: db, facility, year, after, reason, causes, tick.
    """
    row = db.execute('SELECT condition,building,settlement,closed FROM civic_facilities WHERE id=?',
                     (facility,)).fetchone()
    if not row or row[3] is not None or not 0 <= after <= 100:
        raise ValueError('Invalid facility condition change')
    before, building, town, _ = row
    if before == after:
        return None
    previous = db.execute('SELECT event FROM facility_changes WHERE facility=? ORDER BY id DESC LIMIT 1',
                          (facility,)).fetchone()
    if not previous:
        previous = db.execute("""SELECT e.event FROM construction_events e JOIN civic_facilities f
            ON f.project=e.project WHERE f.id=? AND e.stage='completed'""", (facility,)).fetchone()
    links = list(causes)
    if previous:
        links.append((previous[0], 'prior facility condition'))
    kind = 'civic_facility_closed' if after == 0 else 'civic_facility_condition'
    event = provenance.record_after(db, year, kind, None,
                                    f'{building} #{facility} in settlement #{town}: {before} to {after} ({reason})', links)
    db.execute('UPDATE civic_facilities SET condition=?,closed=? WHERE id=?',
               (after, year if after == 0 else None, facility))
    db.execute('INSERT INTO facility_changes(facility,year,before,after,reason,event) VALUES(?,?,?,?,?,?)',
               (facility, year, before, after, reason, event))
    if after == 0:
        from mandate_sim.society import news

        news.add_notice(db, year, town, 'public works',
                        f'{building} #{facility} closed in settlement #{town}', event, lifetime=6)
    repair_affected = after == 0 and db.execute(
        'SELECT 1 FROM civic_repair_work WHERE facility=? AND closed IS NULL', (facility,)).fetchone()
    lesson_affected = before >= 20 > after and db.execute(
        'SELECT 1 FROM school_tutoring WHERE facility=? AND closed IS NULL', (facility,)).fetchone()
    care_affected = before >= 20 > after and db.execute(
        'SELECT 1 FROM spiritual_appointments WHERE facility=? AND closed IS NULL', (facility,)).fetchone()
    if repair_affected or lesson_affected or care_affected:
        tick = scheduler.year_tick(year) if tick is None else tick
        scheduler.schedule(db, due_tick=tick, created_tick=tick, phase=45, kind='facility_closed',
                           subject_type='facility', subject_id=facility, payload={'condition_event': event},
                           dedupe_key=f'facility-closed:{facility}:{event}')
    return event


def notify(db, event):
    """Notify.

    Parameters: db, event.
    """
    facility = event.subject_id
    row = db.execute("""SELECT f.closed FROM facility_changes c JOIN civic_facilities f ON f.id=c.facility
        WHERE c.event=? AND c.facility=? AND c.after<20 AND f.condition<20""",
                     (event.payload['condition_event'], facility)).fetchone()
    if not row:
        return
    work = db.execute("""SELECT q.work FROM school_tutoring q JOIN work_orders w ON w.id=q.work
        WHERE q.facility=? AND q.closed IS NULL AND w.status='active'
        UNION SELECT a.work FROM spiritual_appointments a JOIN work_orders w ON w.id=a.work
        WHERE a.facility=? AND a.closed IS NULL AND w.status='active'
        UNION SELECT r.work FROM civic_repair_work r JOIN work_orders w ON w.id=r.work
        WHERE ? AND r.facility=? AND r.closed IS NULL AND w.status='active' ORDER BY 1""",
                      (facility, facility, row[0] is not None, facility)).fetchall()
    for identity, in work:
        order = tasks.lookup(db, identity)
        if order:
            tasks.interrupt(db, order, event.due_tick,
                            f'Facility unavailable after event #{event.payload["condition_event"]}')


def service(db, facility, year, reason):
    """Service.

    Parameters: db, facility, year, reason.
    """
    previous = db.execute('''SELECT c.event FROM facility_changes c WHERE c.facility=? AND c.year<=?
        ORDER BY c.id DESC LIMIT 1''', (facility, year)).fetchone()
    building, town = db.execute(
        'SELECT building,settlement FROM civic_facilities WHERE id=?', (facility,)).fetchone()
    event = provenance.record_after(db, year, 'civic_service_unavailable', None,
                                    f'{building} #{facility} in settlement #{town}: {reason}',
                                    ((previous[0], 'latest facility condition'),) if previous else ())
    db.execute('INSERT INTO facility_service_events VALUES(?,?,?)', (facility, year, event))


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for facility, year, before, after, reason, event in db.execute("""SELECT
        c.facility,
        c.year,
        c.before,
        c.after,
        c.reason,
        c.event
    FROM facility_changes c JOIN civic_facilities f ON f.id=c.facility
        WHERE f.settlement=? ORDER BY c.year DESC,c.id DESC LIMIT 15 OFFSET ?""", (town, (page - 1) * 15)):
        print(f'{year} | facility #{facility} | {before}->{after} | {reason} | event #{event}')
