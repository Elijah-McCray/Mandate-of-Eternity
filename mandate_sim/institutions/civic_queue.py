"""Persistent, age-ordered access requests for civic halls."""

SCHEMA = """
CREATE TABLE civic_hall_requests(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    service TEXT NOT NULL CHECK(service IN ('hearing','petition','festival')), subject INTEGER NOT NULL,
    requested INTEGER NOT NULL, state TEXT NOT NULL CHECK(state IN ('waiting','booked','used','cancelled')),
    booking INTEGER UNIQUE REFERENCES civic_room_bookings(id), UNIQUE(settlement,service,subject)
);
CREATE INDEX civic_hall_waiting ON civic_hall_requests(settlement,requested,id) WHERE state='waiting';
"""


def sweep(db, town, year):
    """Sweep.

    Parameters: db, town, year.
    """
    db.execute("""UPDATE civic_hall_requests SET state='cancelled' WHERE settlement=? AND state='waiting'
        AND ((service='hearing' AND NOT EXISTS(SELECT 1 FROM civil_cases c WHERE c.id=subject AND c.resolved IS NULL))
          OR (service='petition' AND NOT EXISTS(SELECT 1 FROM resident_petitions p WHERE p.id=subject AND p.decided IS NULL))
          OR (service='festival' AND requested<?))""", (town, year))


def reserve(db, town, year, service, subject, facility, capacity):
    """Reserve.

    Parameters: db, town, year, service, subject, facility, capacity.
    """
    sweep(db, town, year)
    db.execute("""INSERT OR IGNORE INTO civic_hall_requests(settlement,service,subject,requested,state)
        VALUES(?,?,?,?,'waiting')""", (town, service, subject, year))
    request = db.execute("""SELECT
        id,
        state,
        booking
    FROM civic_hall_requests
        WHERE settlement=? AND service=? AND subject=?""", (town, service, subject)).fetchone()
    identity, state, booking = request
    if state in ('booked', 'used'):
        return booking
    if state != 'waiting':
        return None
    occupied = db.execute("""SELECT count(*),coalesce(sum(service='festival'),0) FROM civic_room_bookings
        WHERE facility=? AND year=? AND state IN ('reserved','used')""", (facility, year)).fetchone()
    if occupied[0] >= capacity:
        return None
    queue = db.execute("""SELECT
        id,
        service
    FROM civic_hall_requests WHERE settlement=? AND state='waiting'
        ORDER BY requested,CASE service WHEN 'hearing' THEN 0 WHEN 'petition' THEN 1 ELSE 2 END,id""",
                       (town,)).fetchall()
    eligible = next((rid for rid, kind in queue if kind !=
                    'festival' or occupied[1] < max(1, capacity // 2)), None)
    if eligible != identity:
        return None
    booking = db.execute("""INSERT INTO civic_room_bookings(facility,year,service,subject,state)
        VALUES(?,?,?,?,'reserved')""", (facility, year, service, subject)).lastrowid
    db.execute("UPDATE civic_hall_requests SET state='booked',booking=? WHERE id=?", (booking, identity))
    return booking


def finish(db, booking, success):
    """Finish.

    Parameters: db, booking, success.
    """
    db.execute("""UPDATE civic_hall_requests SET state=? WHERE booking=? AND state='booked'""",
               ('used' if success else 'cancelled', booking))


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, service, subject, year, state, booking in db.execute("""SELECT
        id,
        service,
        subject,
        requested,
        state,
        booking
    FROM civic_hall_requests WHERE settlement=? ORDER BY requested DESC,id DESC
        LIMIT 15 OFFSET ?""", (town, (page - 1) * 15)):
        print(f'Request #{identity} | {service} #{subject} | {year} | {state} | booking {booking}')
