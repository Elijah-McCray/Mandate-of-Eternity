"""Local ferries serving travelers and cargo at unreliable fords."""

from mandate_sim.world.civilization import record
from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE TABLE ferries(
    first INTEGER NOT NULL REFERENCES settlements(id), second INTEGER NOT NULL REFERENCES settlements(id),
    sponsor INTEGER NOT NULL REFERENCES settlements(id), opened INTEGER NOT NULL,
    hull INTEGER NOT NULL CHECK(hull BETWEEN 0 AND 100), capacity INTEGER NOT NULL CHECK(capacity>0),
    closed INTEGER, PRIMARY KEY(first,second), CHECK(first<second)
);
CREATE TABLE ferry_service(
    first INTEGER NOT NULL, second INTEGER NOT NULL, year INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>=0), used INTEGER NOT NULL DEFAULT 0,
    cause TEXT NOT NULL, CHECK(used BETWEEN 0 AND capacity),
    PRIMARY KEY(first,second,year), FOREIGN KEY(first,second) REFERENCES ferries(first,second)
);
CREATE TABLE ferry_passage(
    first INTEGER NOT NULL, second INTEGER NOT NULL, year INTEGER NOT NULL,
    kind TEXT NOT NULL, traveler INTEGER NOT NULL, seats INTEGER NOT NULL CHECK(seats>0),
    PRIMARY KEY(first,second,year,kind,traveler),
    FOREIGN KEY(first,second,year) REFERENCES ferry_service(first,second,year)
);
"""


def commission(db, year):
    """Commission.

    Parameters: db, year.
    """
    for first, second, sponsor in db.execute('''SELECT r.first,r.second,min(r.first,r.second) FROM roads r
        JOIN settlement_economy a ON a.settlement=r.first JOIN settlement_economy b ON b.settlement=r.second
        JOIN settlements x ON x.id=r.first JOIN settlements y ON y.id=r.second
        JOIN regional_relations t ON t.first=r.first AND t.second=r.second
        WHERE r.crossing='ford' AND t.trust>=43 AND x.population+y.population>=250
          AND a.treasury>=21 AND b.treasury>=14 AND (r.first+r.second+?)%5=0
          AND NOT EXISTS (SELECT 1 FROM ferries f WHERE f.first=r.first AND f.second=r.second)
        ORDER BY r.first,r.second''', (year,)).fetchall():
        balances = dict(db.execute('SELECT settlement,treasury FROM settlement_economy WHERE settlement IN (?,?)',
                                   (first, second)))
        if balances[first] < 9 or balances[second] < 7:
            continue
        if not adjust(db, sponsor, 'wood', -5):
            continue
        db.execute('UPDATE settlement_economy SET treasury=treasury-9 WHERE settlement=?', (first,))
        db.execute('UPDATE settlement_economy SET treasury=treasury-7 WHERE settlement=?', (second,))
        db.execute('INSERT INTO ferries VALUES(?,?,?,?,75,18,NULL)', (first, second, sponsor, year))
        record(db, year, 'ferry_commissioned', None,
               f'Opened a ferry between settlement #{first} and settlement #{second}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity
    for first, second, sponsor, hull, capacity, closed, terrain, water in db.execute('''SELECT f.first,f.second,f.sponsor,
        f.hull,f.capacity,f.closed,r.crossing,coalesce(w.outflow,0)
        FROM ferries f JOIN roads r ON r.first=f.first AND r.second=f.second
        JOIN catchments a ON a.settlement=f.first JOIN catchments b ON b.settlement=f.second
        LEFT JOIN water_years w ON w.settlement=CASE WHEN a.downstream=b.settlement THEN a.settlement
             WHEN b.downstream=a.settlement THEN b.settlement END AND w.year=?
        ORDER BY f.first,f.second''', (year,)).fetchall():
        hull = max(0, hull - 3)
        candidates = [row[0] for row in db.execute('''SELECT p.id FROM people p
            JOIN professions f ON f.person=p.id
            WHERE p.home IN (?,?) AND f.profession IN ('artisan','merchant')
              AND p.death IS NULL ORDER BY p.id''', (first, second))]
        slots = labor_capacity.service_slots(db, year, candidates,
                                             'water transport maintenance', 10)
        maintained = bool(slots)
        if maintained:
            worker = slots[0]
            labor_capacity.record_service(db, year, worker,
                                          'water transport maintenance', 'ferry',
                                          first * 1000000 + second, paid=True)
            db.execute('''INSERT INTO events(year,kind,person,detail)
                VALUES(?,?,?,?)''', (year, 'ferry_maintenance', worker,
                                     f'Worker #{worker} maintained ferry #{first}-{second}'))
        if hull < 60 and maintained and adjust(db, sponsor, 'wood', -2):
            hull = min(100, hull + 16)
        if terrain == 'bridge':
            served = 0
            cause = 'bridge replaced crossing'
        elif water < 13:
            served = 0
            cause = 'water too low'
        elif hull < 18:
            served = 0
            cause = 'maintenance required'
        else:
            served = max(2, capacity * hull // 100)
            cause = 'operating'
        last_closed = (closed or year) if served == 0 else None
        db.execute('UPDATE ferries SET hull=?,closed=? WHERE first=? AND second=?',
                   (hull, last_closed, first, second))
        db.execute('INSERT INTO ferry_service(first,second,year,capacity,cause) VALUES(?,?,?,?,?)',
                   (first, second, year, served, cause))


def pass_through(db, year, origin, destination, kind, traveler, units):
    """Pass through.

    Parameters: db, year, origin, destination, kind, traveler, units.
    """
    first, second = sorted((origin, destination))
    exists = db.execute('''SELECT 1 FROM ferry_passage WHERE first=? AND second=? AND year=? AND kind=? AND traveler=?''',
                        (first, second, year, kind, traveler)).fetchone()
    if exists:
        return True
    paid = db.execute('''UPDATE ferry_service SET used=used+? WHERE first=? AND second=? AND year=?
                      AND used+?<=capacity''', (units, first, second, year, units)).rowcount
    if not paid:
        return False
    db.execute('INSERT INTO ferry_passage VALUES(?,?,?,?,?,?)',
               (first, second, year, kind, traveler, units))
    return True


def inspect(db, town):
    """Inspect.

    Parameters: db, town.
    """
    for first, second, year, hull, capacity, closed in db.execute('''SELECT
        first,
        second,
        opened,
        hull,
        capacity,
        closed
    FROM ferries WHERE first=? OR second=? ORDER BY first,second''', (town, town)):
        peer = second if first == town else first
        print(f'Ferry to settlement #{peer} | opened {year} | hull {hull} | capacity {capacity}' +
              (f' | suspended since {closed}' if closed is not None else ''))
        for since, used, available, cause in db.execute('''SELECT
            year,
            used,
            capacity,
            cause
        FROM ferry_service
            WHERE first=? AND second=? ORDER BY year DESC LIMIT 5''', (first, second)):
            print(f'  Year {since} | {used}/{available} passages | {cause}')
