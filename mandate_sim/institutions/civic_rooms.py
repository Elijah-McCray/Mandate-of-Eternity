"""Shared civic hall access for hearings, petitions and public gatherings."""

SCHEMA = """
CREATE TABLE civic_room_bookings(
    id INTEGER PRIMARY KEY, facility INTEGER NOT NULL REFERENCES civic_facilities(id),
    year INTEGER NOT NULL, service TEXT NOT NULL CHECK(service IN ('hearing','petition','festival')),
    subject INTEGER NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','used','cancelled')),
    reason TEXT, UNIQUE(facility,year,service,subject)
);
CREATE INDEX civic_room_load ON civic_room_bookings(facility,year,state);
"""


def reserve(db, town, year, service, subject, person=None):
    """Reserve.

    Parameters: db, town, year, service, subject, person.
    """
    from mandate_sim.economy import facility_operations, facility_access
    from mandate_sim.institutions import civic_queue
    if service not in ('hearing', 'petition', 'festival'):
        raise ValueError('Unknown civic room service')
    room = db.execute('''SELECT
        id,
        condition
    FROM civic_facilities WHERE settlement=? AND building='Civic Hall'
        AND closed IS NULL ORDER BY condition DESC,id LIMIT 1''', (town,)).fetchone()
    if not room:
        return -1
    facility, condition = room
    if not facility_access.decide(db, facility, service, year, subject, person):
        return None
    existing = db.execute('''SELECT
        id,
        state
    FROM civic_room_bookings WHERE facility=? AND year=?
        AND service=? AND subject=?''', (facility, year, service, subject)).fetchone()
    if existing:
        return existing[0] if existing[1] != 'cancelled' else None
    capacity = min(max(1, condition // 20), facility_operations.slots(db, facility, year))
    return civic_queue.reserve(db, town, year, service, subject, facility, capacity)


def finish(db, booking, success=True, reason=None):
    """Finish.

    Parameters: db, booking, success, reason.
    """
    if booking is None or booking == -1:
        return
    db.execute('''UPDATE civic_room_bookings SET state=?,reason=? WHERE id=? AND state='reserved' ''',
               ('used' if success else 'cancelled', reason, booking))
    from mandate_sim.institutions import civic_queue
    civic_queue.finish(db, booking, success)


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, facility, year, service, subject, state in db.execute('''SELECT
        b.id,
        b.facility,
        b.year,
        b.service,
        b.subject,
        b.state
    FROM civic_room_bookings b JOIN civic_facilities f ON f.id=b.facility
        WHERE f.settlement=? ORDER BY b.year DESC,b.id DESC LIMIT 15 OFFSET ?''', (town, (page - 1) * 15)):
        print(f'#{identity} | hall #{facility} | {year} | {service} #{subject} | {state}')
