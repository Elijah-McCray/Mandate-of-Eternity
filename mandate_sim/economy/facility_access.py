"""Dated access policies and decisions for staffed public facilities."""

from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record

SERVICES = {
    'Civic Hall': ('hearing', 'petition', 'festival'),
    'Trade School': ('instruction', 'tutoring', 'archive access'),
    'Waystation': ('lodging',),
    'Granary': ('storage protection',),
    'Dispensary': ('medicine preparation', 'treatment', 'follow-up', 'spiritual care'),
}
MODES = ('public', 'residents', 'closed')

SCHEMA = """
CREATE TABLE facility_access_policies(
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), service TEXT NOT NULL,
    effective INTEGER NOT NULL CHECK(effective>=0), mode TEXT NOT NULL CHECK(mode IN ('public','residents','closed')),
    PRIMARY KEY(facility,service,effective)
);
CREATE TABLE facility_access_decisions(
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    service TEXT NOT NULL, subject INTEGER NOT NULL, person INTEGER REFERENCES people(id),
    allowed INTEGER NOT NULL CHECK(allowed IN (0,1)), reason TEXT NOT NULL,
    PRIMARY KEY(facility,year,service,subject)
);
CREATE INDEX facility_access_history ON facility_access_decisions(facility,year DESC);
"""

CHANGE_SCHEMA = """
CREATE TABLE facility_policy_changes(
    event INTEGER PRIMARY KEY REFERENCES events(id),
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), service TEXT NOT NULL,
    prior TEXT NOT NULL, current TEXT NOT NULL, tick INTEGER NOT NULL CHECK(tick>=0),
    wake INTEGER UNIQUE REFERENCES scheduled_events(id),
    interrupted INTEGER CHECK(interrupted>=0)
);
CREATE INDEX facility_policy_change_history ON facility_policy_changes(facility,tick DESC,event DESC);
"""


def policy(db, facility, service, year):
    """Policy.

    Parameters: db, facility, service, year.
    """
    row = db.execute("""SELECT mode FROM facility_access_policies WHERE facility=? AND service=?
        AND effective<=? ORDER BY effective DESC LIMIT 1""", (facility, service, year)).fetchone()
    if service in ('tutoring', 'archive access', 'spiritual care'):
        instruction = policy(db, facility, 'treatment' if service ==
                             'spiritual care' else 'instruction', year)
        if instruction == 'closed' or row is None:
            return instruction
        if instruction == 'residents' and row[0] == 'public':
            return instruction
    return row[0] if row else 'public'


def set_policy(db, facility, service, mode, year, *, tick):
    """Set policy.

    Parameters: db, facility, service, mode, year, tick.
    """
    row = db.execute('SELECT building,closed FROM civic_facilities WHERE id=?',
                     (facility,)).fetchone()
    if (not row or row[1] is not None or service not in SERVICES.get(row[0], ()) or mode not in MODES or
            (service == 'storage protection' and mode == 'residents') or year < 0):
        raise ValueError('Invalid facility access policy.')
    before = policy(db, facility, service, year)
    db.execute("""INSERT INTO facility_access_policies VALUES(?,?,?,?)
        ON CONFLICT(facility,service,effective) DO UPDATE SET mode=excluded.mode""",
               (facility, service, year, mode))
    after = policy(db, facility, service, year)
    if before == after:
        return
    cause = record(db, year, 'facility_policy_changed', None,
                   f'Facility #{facility} {service}: {before} to {after}')
    wake = None
    if (service in ('instruction', 'tutoring') and db.execute(
        'SELECT 1 FROM school_tutoring WHERE facility=? AND closed IS NULL', (facility,)
    ).fetchone()) or (service in ('treatment', 'spiritual care') and db.execute(
        'SELECT 1 FROM spiritual_appointments WHERE facility=? AND closed IS NULL', (facility,)
    ).fetchone()):
        wake = scheduler.schedule(db, due_tick=tick, created_tick=tick, phase=25, kind='facility_policy_changed',
                                  subject_type='facility', subject_id=facility, payload={'cause': cause},
                                  dedupe_key=f'facility-policy:{facility}:{cause}')
    db.execute('INSERT INTO facility_policy_changes VALUES(?,?,?,?,?,?,?,?)',
               (cause, facility, service, before, after, tick, wake, None if wake else 0))


def notify(db, event):
    """Notify.

    Parameters: db, event.
    """
    change = db.execute("""SELECT
        event,
        facility
    FROM facility_policy_changes WHERE wake=?
        AND event=? AND interrupted IS NULL""", (event.id, event.payload['cause'])).fetchone()
    if change is None:
        return
    cause, facility = change
    year = event.due_tick // scheduler.DAYS_PER_YEAR
    rows = db.execute("""SELECT
        q.work,
        q.pupil
    FROM school_tutoring q JOIN work_orders w ON w.id=q.work
        WHERE q.facility=? AND q.closed IS NULL AND w.status='active' ORDER BY q.work""", (facility,)).fetchall()
    interrupted = 0
    for work, pupil in rows:
        order = tasks.lookup(db, work)
        if order and not decide(db, facility, 'tutoring', year, work, pupil):
            interrupted += int(tasks.interrupt(db, order, event.due_tick,
                               f'Facility policy changed at event #{cause}'))
    for work, patient, case in db.execute("""SELECT
        work,
        patient,
        case_id
    FROM spiritual_appointments
            WHERE facility=? AND closed IS NULL ORDER BY work""", (facility,)).fetchall():
        order = tasks.lookup(db, work)
        if order and not decide(db, facility, 'spiritual care', year, case, patient):
            interrupted += int(tasks.interrupt(db, order, event.due_tick,
                               f'Care policy changed at event #{cause}'))
    db.execute('UPDATE facility_policy_changes SET interrupted=? WHERE event=?', (interrupted, cause))


def history(db, facility, page=1):
    """History.

    Parameters: db, facility, page.
    """
    for service, before, after, tick, event, interrupted in page_rows(db, """
        SELECT service,prior,current,tick,event,interrupted FROM facility_policy_changes
        WHERE facility=? ORDER BY tick DESC,event DESC
    """, (facility,), page):
        result = 'pending' if interrupted is None else f'{interrupted} interruptions'
        print(f'Tick {tick} | {service} {before} to {after} | event #{event} | {result}')


def decide(db, facility, service, year, subject, person=None):
    """Decide.

    Parameters: db, facility, service, year, subject, person.
    """
    row = db.execute("""SELECT f.building,f.settlement,f.closed,f.condition,
            coalesce(o.slots,c.slots,0)
        FROM civic_facilities f LEFT JOIN facility_operations o ON o.facility=f.id AND o.year=?
        LEFT JOIN clinic_operations c ON c.facility=f.id AND c.year=?
        WHERE f.id=?""", (year, year, facility)).fetchone()
    if not row or service not in SERVICES.get(row[0], ()):
        raise ValueError('Unknown facility service.')
    building, town, closed, condition, slots = row
    mode = policy(db, facility, service, year)
    if closed is not None or condition < 20 or not slots:
        allowed, reason = False, 'facility not operating'
    elif mode == 'closed':
        allowed, reason = False, 'service closed by policy'
    elif mode == 'residents':
        resident = db.execute('SELECT 1 FROM people WHERE id=? AND home=? AND death IS NULL',
                              (person, town)).fetchone() if person is not None else None
        allowed, reason = bool(resident), 'resident access' if resident else 'resident required'
    else:
        allowed, reason = True, 'public access'
    db.execute("""INSERT INTO facility_access_decisions VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(facility,year,service,subject) DO UPDATE SET person=excluded.person,
        allowed=excluded.allowed,reason=excluded.reason""",
               (facility, year, service, subject, person, int(allowed), reason))
    return allowed


def inspect(db, facility, page=1):
    """Inspect.

    Parameters: db, facility, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    row = db.execute('SELECT building FROM civic_facilities WHERE id=?', (facility,)).fetchone()
    if not row:
        print('No such facility.')
        return
    year = int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
    for service in SERVICES.get(row[0], ()):
        print(f'{service} | {policy(db,facility,service,year)}')
    for date, service, subject, allowed, reason in db.execute("""SELECT
        year,
        service,
        subject,
        allowed,
        reason
    FROM facility_access_decisions WHERE facility=? ORDER BY year DESC,service,subject
        LIMIT 15 OFFSET ?""", (facility, (page - 1) * 15)):
        print(f'{date} | {service} #{subject} | {"allowed" if allowed else "denied"} | {reason}')
