"""Shared archive desk capacity and dated service requests."""

SCHEMA = """
CREATE TABLE archive_bookings(
    id INTEGER PRIMARY KEY, library INTEGER NOT NULL REFERENCES libraries(id),
    person INTEGER NOT NULL REFERENCES people(id), folio INTEGER NOT NULL REFERENCES folios(id),
    service TEXT NOT NULL CHECK(service IN ('reading','loan')), requested INTEGER NOT NULL,
    deadline INTEGER NOT NULL, service_year INTEGER, closed INTEGER,
    state TEXT NOT NULL CHECK(state IN ('queued','admitted','fulfilled','cancelled','expired')),
    reason TEXT, CHECK(deadline>=requested),
    CHECK((state IN ('fulfilled','cancelled','expired'))=(closed IS NOT NULL))
);
CREATE UNIQUE INDEX current_archive_request ON archive_bookings(library,person,service)
    WHERE state IN ('queued','admitted');
CREATE INDEX archive_booking_queue ON archive_bookings(library,state,requested,id);
CREATE INDEX archive_booking_capacity ON archive_bookings(library,service_year,state);
"""


def capacity(db, library):
    row=db.execute('''SELECT p.comprehension,coalesce(a.literacy,0),p.death,l.closed
        FROM libraries l JOIN people p ON p.id=l.archivist LEFT JOIN academic_profiles a ON a.person=p.id
        WHERE l.id=?''',(library,)).fetchone()
    if not row or row[2] is not None or row[3] is not None:
        return 0
    return max(2,min(16,2+row[0]//12+row[1]//15))


def request(db, library, person, folio, service, year, deadline):
    if service not in ('reading','loan') or deadline<year:
        raise ValueError('Invalid archive request')
    prior=db.execute('''SELECT id FROM archive_bookings WHERE library=? AND person=? AND service=?
        AND state IN ('queued','admitted')''',(library,person,service)).fetchone()
    if prior:
        return prior[0]
    if not db.execute('SELECT 1 FROM folios WHERE id=? AND library=?',(folio,library)).fetchone():
        raise ValueError('Folio belongs to another archive')
    return db.execute('''INSERT INTO archive_bookings(library,person,folio,service,requested,deadline,state)
        VALUES(?,?,?,?,?,?,'queued')''',(library,person,folio,service,year,deadline)).lastrowid


def admit(db, booking, year):
    row=db.execute('''SELECT library,service,requested,deadline,state FROM archive_bookings WHERE id=?''',
                   (booking,)).fetchone()
    if not row or row[4]!='queued' or not row[2]<=year<=row[3]:
        return False
    library,service,_,_,_=row
    limit=capacity(db,library)
    if service=='loan':
        limit=min(limit,max(1,limit//3))
        used=db.execute('''SELECT count(*) FROM archive_bookings WHERE library=? AND service_year=?
            AND service='loan' AND state IN ('admitted','fulfilled')''',(library,year)).fetchone()[0]
    else:
        used=0
    total=db.execute('''SELECT count(*) FROM archive_bookings WHERE library=? AND service_year=?
        AND state IN ('admitted','fulfilled')''',(library,year)).fetchone()[0]
    if total>=capacity(db,library) or used>=limit:
        return False
    earlier=db.execute('''SELECT 1 FROM archive_bookings WHERE library=? AND service=? AND state='queued'
        AND deadline>=? AND (requested<? OR (requested=? AND id<?)) LIMIT 1''',
        (library,service,year,row[2],row[2],booking)).fetchone()
    if earlier:
        return False
    db.execute("UPDATE archive_bookings SET state='admitted',service_year=? WHERE id=?",(year,booking))
    return True


def close(db, booking, year, state, reason):
    if state not in ('fulfilled','cancelled','expired'):
        raise ValueError('Invalid booking outcome')
    db.execute('''UPDATE archive_bookings SET state=?,closed=?,reason=? WHERE id=?
        AND state IN ('queued','admitted')''',(state,year,reason,booking))


def sweep(db, year):
    db.execute('''UPDATE archive_bookings SET state='expired',closed=?,reason='deadline passed'
        WHERE state='queued' AND deadline<?''',(year,year))
    db.execute('''UPDATE archive_bookings SET state='cancelled',closed=?,reason='reader or archive unavailable'
        WHERE state='queued' AND (person IN (SELECT id FROM people WHERE death IS NOT NULL)
          OR library IN (SELECT id FROM libraries WHERE closed IS NOT NULL))''',(year,))


def inspect(db, library, page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    print(f'Archive #{library} annual service capacity: {capacity(db,library)}')
    for identity,person,folio,service,requested,year,state,reason in db.execute('''SELECT id,person,folio,
        service,requested,service_year,state,reason FROM archive_bookings WHERE library=?
        ORDER BY requested DESC,id DESC LIMIT 15 OFFSET ?''',(library,(page-1)*15)):
        print(f'#{identity} | {service} | reader #{person} | folio #{folio} | requested {requested} '
              f'| year {year if year is not None else "-"} | {state} | {reason or "-"}')
