"""Immutable annual labor snapshots shared by production and household wages."""

from mandate_sim.runtime.scheduler import DAYS_PER_YEAR, year_tick


def ensure_schema(db):
    """Install annual labor ledgers before the first annual capture."""
    db.execute("""CREATE TABLE IF NOT EXISTS economic_labor_periods(
        year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
        settlement INTEGER NOT NULL, profession TEXT NOT NULL,
        reserved_days INTEGER NOT NULL CHECK(reserved_days BETWEEN 0 AND 365),
        available_days INTEGER NOT NULL CHECK(available_days BETWEEN 0 AND 365),
        PRIMARY KEY(year,person))""")
    db.execute("""CREATE TABLE IF NOT EXISTS economic_labor_closures(
        year INTEGER PRIMARY KEY, start_tick INTEGER NOT NULL, end_tick INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS economic_labor_services(
        year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
        activity TEXT NOT NULL, source_type TEXT NOT NULL, source_id INTEGER NOT NULL,
        PRIMARY KEY(year,activity,source_type,source_id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS economic_service_rates(
        activity TEXT PRIMARY KEY, annual_units INTEGER NOT NULL CHECK(annual_units>0),
        days_per_unit INTEGER NOT NULL CHECK(days_per_unit>0))""")
    db.execute("""CREATE TABLE IF NOT EXISTS economic_labor_claims(
        year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
        activity TEXT NOT NULL REFERENCES economic_service_rates(activity),
        source_type TEXT NOT NULL, source_id INTEGER NOT NULL,
        days INTEGER NOT NULL CHECK(days>0), paid INTEGER NOT NULL DEFAULT 0 CHECK(paid IN (0,1)),
        PRIMARY KEY(year,activity,source_type,source_id))""")
    claim_columns = {row[1] for row in db.execute("PRAGMA table_info('economic_labor_claims')")}
    if 'paid' not in claim_columns:
        db.execute('''ALTER TABLE economic_labor_claims ADD COLUMN paid INTEGER NOT NULL DEFAULT 0
            CHECK(paid IN (0,1))''')
    db.execute('''CREATE INDEX IF NOT EXISTS economic_service_person_year
        ON economic_labor_services(person,year,activity)''')
    db.execute('''CREATE INDEX IF NOT EXISTS economic_claim_person_year
        ON economic_labor_claims(person,year,paid)''')


def capture(db, year):
    """Capture an immutable annual labor snapshot."""
    ensure_schema(db)
    if db.execute('SELECT 1 FROM economic_labor_closures WHERE year=?', (year,)).fetchone():
        return
    # Annual phases at year y settle the elapsed interval [y-1,y).
    end = year_tick(year)
    start = max(0, end - DAYS_PER_YEAR)
    intervals = {}
    changes = {}
    for identity, tick, prior, revised in db.execute("""SELECT
        reservation,
        tick,
        prior_due,
        due
    FROM practice_reservation_changes c
            WHERE EXISTS (SELECT 1 FROM practice_reservations r WHERE r.id=c.reservation
                AND r.started<? AND (r.released IS NULL OR r.released>?))
            ORDER BY reservation,tick,id""", (end, start)):
        changes.setdefault(identity, []).append((tick, prior, revised))
    for identity, person, began, due, released in db.execute("""SELECT
        id,
        person,
        started,
        due,
        released
    FROM practice_reservations WHERE started<?
        AND (released IS NULL OR released>?) ORDER BY person,started,id""", (end, start)):
        history = changes.get(identity, [])
        deadline = history[0][1] if history else due
        segment = began
        limit = min(end, released if released is not None else end)
        # Each deadline applies only until the next revision. A late extension
        # does not retroactively occupy the gap after the earlier deadline.
        for tick, prior, revised in history:
            left, right = max(start, segment), min(limit, tick, deadline)
            if right > left:
                intervals.setdefault(person, []).append((left, right))
            segment = max(segment, tick)
            deadline = revised
        left, right = max(start, segment), min(limit, deadline)
        if right > left:
            intervals.setdefault(person, []).append((left, right))
    occupied_days = {}
    for person, segments in intervals.items():
        occupied = 0
        cursor = start
        for left, right in sorted(segments):
            occupied += max(0, right - max(cursor, left))
            cursor = max(cursor, right)
        if occupied:
            occupied_days[person] = occupied
    db.executemany('INSERT INTO activity_occupancy VALUES(?,?,?)',
                   ((year, person, days) for person, days in occupied_days.items()))
    # The occupied-day records above are already persisted. One set-based
    # insertion avoids constructing a second population-wide Python list and
    # allows long-lived practitioners to retain ordinary economic capacity.
    db.execute('''INSERT INTO economic_labor_periods
        SELECT ?,p.id,p.home,f.profession,coalesce(o.occupied,0),?-coalesce(o.occupied,0)
        FROM people p JOIN professions f ON f.person=p.id
        LEFT JOIN activity_occupancy o ON o.person=p.id AND o.year=?
        WHERE (p.death IS NULL OR p.death>=?) AND p.birth<=?-16
          AND (p.birth>=?-70 OR p.realm>0 OR EXISTS (SELECT 1 FROM path_practitioners q WHERE q.person=p.id))
        ORDER BY p.id''', (year,DAYS_PER_YEAR,year,year,year,year))
    db.execute('INSERT INTO economic_labor_closures VALUES(?,?,?)', (year, start, end))


def _ensure_capacity_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS economic_capacity_carry(
        owner_type TEXT NOT NULL, owner INTEGER NOT NULL, activity TEXT NOT NULL,
        remainder INTEGER NOT NULL CHECK(remainder BETWEEN 0 AND 364),
        PRIMARY KEY(owner_type,owner,activity))""")
    db.execute("""CREATE TABLE IF NOT EXISTS economic_capacity_history(
        year INTEGER NOT NULL, owner_type TEXT NOT NULL, owner INTEGER NOT NULL,
        activity TEXT NOT NULL, numerator INTEGER NOT NULL, prior INTEGER NOT NULL,
        units INTEGER NOT NULL, remainder INTEGER NOT NULL,
        PRIMARY KEY(year,owner_type,owner,activity))""")
    db.execute('''CREATE INDEX IF NOT EXISTS economic_capacity_by_owner
        ON economic_capacity_history(owner_type,owner,activity,year)''')


def whole_capacity(db, year, owner_type, owner, activity, numerator):
    """Convert day-weighted capacity to units, retaining fractional capacity.

    The dated result makes repeated reads stable. Only the fractional unit is
    carried forward; unused whole capacity expires with the economic period.
    """
    if numerator < 0:
        raise ValueError('Capacity cannot be negative')
    _ensure_capacity_tables(db)
    key = (owner_type, owner, activity)
    existing = db.execute("""SELECT units FROM economic_capacity_history
        WHERE year=? AND owner_type=? AND owner=? AND activity=?""", (year, *key)).fetchone()
    if existing:
        return existing[0]
    later = db.execute("""SELECT 1 FROM economic_capacity_history WHERE year>?
        AND owner_type=? AND owner=? AND activity=? LIMIT 1""", (year, *key)).fetchone()
    if later:
        raise ValueError('Cannot settle capacity before an existing later period')
    row = db.execute("""SELECT remainder FROM economic_capacity_carry
        WHERE owner_type=? AND owner=? AND activity=?""", key).fetchone()
    prior = row[0] if row else 0
    units, remainder = divmod(numerator + prior, DAYS_PER_YEAR)
    db.execute('INSERT INTO economic_capacity_history VALUES(?,?,?,?,?,?,?,?)',
               (year, *key, numerator, prior, units, remainder))
    db.execute("""INSERT INTO economic_capacity_carry VALUES(?,?,?,?)
        ON CONFLICT(owner_type,owner,activity) DO UPDATE SET remainder=excluded.remainder""",
               (*key, remainder))
    return units


def working_days(db, year, person):
    """Working days.

    Parameters: db, year, person.
    """
    row = db.execute("""SELECT l.available_days-coalesce(a.days,0)
        FROM economic_labor_periods l LEFT JOIN ordinary_practice a
        ON a.year=l.year AND a.person=l.person WHERE l.year=? AND l.person=?""", (year, person)).fetchone()
    return max(0, row[0]) if row else 0


def service_slots(db, year, people, activity, annual_units):
    """Return unused annual service places, weighted by elapsed availability.

    Consumers share an activity key when they draw from the same service
    budget. Returning a place does not consume it: only an actual fulfilled
    service calls record_service. Fractional capacity uses the common carry.
    """
    if type(annual_units) is not int or annual_units < 1:
        raise ValueError('Annual service capacity must be a positive integer')
    capture(db, year)
    db.execute("""CREATE TABLE IF NOT EXISTS economic_labor_services(
        year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
        activity TEXT NOT NULL, source_type TEXT NOT NULL, source_id INTEGER NOT NULL,
        PRIMARY KEY(year,activity,source_type,source_id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS economic_service_rates(
        activity TEXT PRIMARY KEY, annual_units INTEGER NOT NULL CHECK(annual_units>0),
        days_per_unit INTEGER NOT NULL CHECK(days_per_unit>0))""")
    db.execute("""CREATE TABLE IF NOT EXISTS economic_labor_claims(
        year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
        activity TEXT NOT NULL REFERENCES economic_service_rates(activity),
        source_type TEXT NOT NULL, source_id INTEGER NOT NULL,
        days INTEGER NOT NULL CHECK(days>0), paid INTEGER NOT NULL DEFAULT 0 CHECK(paid IN (0,1)),
        PRIMARY KEY(year,activity,source_type,source_id))""")
    rate = max(1, DAYS_PER_YEAR // annual_units)
    configured = db.execute('SELECT annual_units,days_per_unit FROM economic_service_rates WHERE activity=?',
                            (activity,)).fetchone()
    if configured is None:
        db.execute('INSERT INTO economic_service_rates VALUES(?,?,?)',
                   (activity, annual_units, rate))
    elif configured != (annual_units, rate):
        raise ValueError('Annual service rate changed after use')
    _ensure_capacity_tables(db)
    slots = []
    ordered = list(dict.fromkeys(people))
    # Read capacity, used service units and all labor claims in bounded SQL
    # batches rather than executing seven statements for every candidate.
    # Preserve supplied order, snapshot math and fractional carry exactly.
    for begin in range(0,len(ordered),300):
        batch = ordered[begin:begin+300]
        values = ','.join('(?)' for _ in batch)
        rows = db.execute(f'''WITH selected(person) AS (VALUES {values})
            SELECT l.person,l.available_days,coalesce(a.days,0),h.units,coalesce(c.remainder,0),
                EXISTS(SELECT 1 FROM economic_capacity_history later WHERE later.owner_type='person'
                    AND later.owner=l.person AND later.activity=? AND later.year>?),
                (SELECT count(*) FROM economic_labor_services s WHERE s.year=l.year AND s.person=l.person AND s.activity=?),
                (SELECT coalesce(sum(k.days),0) FROM economic_labor_claims k WHERE k.year=l.year AND k.person=l.person)
            FROM selected i JOIN economic_labor_periods l ON l.person=i.person AND l.year=?
            LEFT JOIN ordinary_practice a ON a.year=l.year AND a.person=l.person
            LEFT JOIN economic_capacity_history h ON h.year=l.year AND h.owner_type='person' AND h.owner=l.person AND h.activity=?
            LEFT JOIN economic_capacity_carry c ON c.owner_type='person' AND c.owner=l.person AND c.activity=?''',
            (*batch,activity,year,activity,year,activity,activity)).fetchall()
        by_person = {row[0]:row for row in rows}
        new_history=[]
        new_carry=[]
        for person in batch:
            row = by_person.get(person)
            if row is None:
                continue
            _,available,practice,capacity,prior,later,used,claimed=row
            if capacity is None:
                if later:
                    raise ValueError('Cannot settle capacity before an existing later period')
                numerator=available*annual_units
                capacity,remainder=divmod(numerator+prior,DAYS_PER_YEAR)
                new_history.append((year,'person',person,activity,numerator,prior,capacity,remainder))
                new_carry.append(('person',person,activity,remainder))
            remaining=max(0,available-practice-claimed)
            slots.append([person,max(0,min(capacity-used,remaining//rate))])
        db.executemany('INSERT INTO economic_capacity_history VALUES(?,?,?,?,?,?,?,?)',new_history)
        db.executemany('''INSERT INTO economic_capacity_carry VALUES(?,?,?,?)
            ON CONFLICT(owner_type,owner,activity) DO UPDATE SET remainder=excluded.remainder''',new_carry)
    # Round-robin assignment avoids placing every patient with the first healer.
    result = []
    while any(remaining for _, remaining in slots):
        for slot in slots:
            if slot[1]:
                result.append(slot[0])
                slot[1] -= 1
    return result


def record_service(db, year, person, activity, source_type, source_id, *, paid=False):
    """Record a fulfilled service in the caller's settlement transaction."""
    rate = db.execute('SELECT annual_units,days_per_unit FROM economic_service_rates WHERE activity=?',
                      (activity,)).fetchone()
    availability = db.execute('SELECT available_days FROM economic_labor_periods WHERE year=? AND person=?',
                              (year, person)).fetchone()
    claimed = db.execute('''SELECT coalesce(sum(days),0) FROM economic_labor_claims
        WHERE year=? AND person=?''', (year, person)).fetchone()[0]
    if rate is None or availability is None:
        raise ValueError('Annual labor service has no capacity snapshot')
    capacity = whole_capacity(db, year, 'person', person, activity, availability[0] * rate[0])
    used = db.execute('''SELECT count(*) FROM economic_labor_services
        WHERE year=? AND person=? AND activity=?''', (year, person, activity)).fetchone()[0]
    if used >= capacity or claimed + rate[1] > working_days(db, year, person):
        raise ValueError('Annual labor service exceeds available person-days')
    db.execute('INSERT INTO economic_labor_services VALUES(?,?,?,?,?)',
               (year, person, activity, source_type, source_id))
    db.execute('INSERT INTO economic_labor_claims VALUES(?,?,?,?,?,?,?)',
               (year, person, activity, source_type, source_id, rate[1], int(paid)))


def inspect_person(db, person):
    """Inspect person.

    Parameters: db, person.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='economic_labor_periods'").fetchone():
        return
    for year, profession, reserved, available in db.execute('''SELECT
        year,
        profession,
        reserved_days,
        available_days
    FROM economic_labor_periods WHERE person=?
            ORDER BY year DESC LIMIT 10''', (person,)):
        print(f'  Labor {year} | {profession} | reserved {reserved} days | available {available} days')
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='economic_labor_services'").fetchone():
        for year, activity, count in db.execute('''SELECT year,activity,count(*)
                FROM economic_labor_services WHERE person=? GROUP BY year,activity
                ORDER BY year DESC,activity LIMIT 10''', (person,)):
            print(f'  Service {year} | {activity}: {count} fulfilled')
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='economic_labor_claims'").fetchone():
        for year, days, paid in db.execute('''SELECT year,sum(days),sum(CASE WHEN paid THEN days ELSE 0 END)
                FROM economic_labor_claims
                WHERE person=? GROUP BY year ORDER BY year DESC LIMIT 10''', (person,)):
            print(f'  Annual services {year} | {days} labor days claimed | {paid} separately paid')
