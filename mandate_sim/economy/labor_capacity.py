"""Immutable annual labor snapshots shared by production and household wages."""

from mandate_sim.runtime.scheduler import DAYS_PER_YEAR, year_tick


def capture(db, year):
    # Additive lazy migration: historical economy and wage rows remain untouched.
    db.execute("""CREATE TABLE IF NOT EXISTS economic_labor_periods(
        year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
        settlement INTEGER NOT NULL, profession TEXT NOT NULL,
        reserved_days INTEGER NOT NULL CHECK(reserved_days BETWEEN 0 AND 365),
        available_days INTEGER NOT NULL CHECK(available_days BETWEEN 0 AND 365),
        PRIMARY KEY(year,person))""")
    db.execute("""CREATE TABLE IF NOT EXISTS economic_labor_closures(
        year INTEGER PRIMARY KEY, start_tick INTEGER NOT NULL, end_tick INTEGER NOT NULL)""")
    if db.execute('SELECT 1 FROM economic_labor_closures WHERE year=?',(year,)).fetchone():
        return
    # Annual phases at year y settle the elapsed interval [y-1,y).
    end = year_tick(year)
    start = max(0, end-DAYS_PER_YEAR)
    intervals = {}
    changes = {}
    for identity, tick, prior, revised in db.execute("""SELECT reservation,tick,prior_due,due
            FROM practice_reservation_changes c
            WHERE EXISTS (SELECT 1 FROM practice_reservations r WHERE r.id=c.reservation
                AND r.started<? AND (r.released IS NULL OR r.released>?))
            ORDER BY reservation,tick,id""", (end,start)):
        changes.setdefault(identity,[]).append((tick,prior,revised))
    for identity, person, began, due, released in db.execute("""SELECT id,person,started,due,released
        FROM practice_reservations WHERE started<?
        AND (released IS NULL OR released>?) ORDER BY person,started,id""", (end,start)):
        history = changes.get(identity,[])
        deadline = history[0][1] if history else due
        segment = began
        limit = min(end,released if released is not None else end)
        # Each deadline applies only until the next revision. A late extension
        # does not retroactively occupy the gap after the earlier deadline.
        for tick, prior, revised in history:
            left, right = max(start,segment), min(limit,tick,deadline)
            if right > left:
                intervals.setdefault(person,[]).append((left,right))
            segment = max(segment,tick)
            deadline = revised
        left, right = max(start,segment), min(limit,deadline)
        if right > left:
            intervals.setdefault(person,[]).append((left,right))
    rows = []
    for person, home, profession in db.execute("""SELECT p.id,p.home,f.profession
        FROM people p JOIN professions f ON f.person=p.id
        WHERE (p.death IS NULL OR p.death>=?) AND ?-p.birth BETWEEN 16 AND 70 ORDER BY p.id""",
        (year,year)):
        occupied = 0
        cursor = start
        for left,right in sorted(intervals.get(person,[])):
            occupied += max(0,right-max(cursor,left))
            cursor = max(cursor,right)
        rows.append((year,person,home,profession,occupied,DAYS_PER_YEAR-occupied))
    db.executemany('INSERT INTO economic_labor_periods VALUES(?,?,?,?,?,?)',rows)
    db.execute('INSERT INTO economic_labor_closures VALUES(?,?,?)',(year,start,end))


def whole_capacity(db, year, owner_type, owner, activity, numerator):
    """Convert day-weighted capacity to units, retaining fractional capacity.

    The dated result makes repeated reads stable. Only the fractional unit is
    carried forward; unused whole capacity expires with the economic period.
    """
    if numerator < 0:
        raise ValueError('Capacity cannot be negative')
    db.execute("""CREATE TABLE IF NOT EXISTS economic_capacity_carry(
        owner_type TEXT NOT NULL, owner INTEGER NOT NULL, activity TEXT NOT NULL,
        remainder INTEGER NOT NULL CHECK(remainder BETWEEN 0 AND 364),
        PRIMARY KEY(owner_type,owner,activity))""")
    db.execute("""CREATE TABLE IF NOT EXISTS economic_capacity_history(
        year INTEGER NOT NULL, owner_type TEXT NOT NULL, owner INTEGER NOT NULL,
        activity TEXT NOT NULL, numerator INTEGER NOT NULL, prior INTEGER NOT NULL,
        units INTEGER NOT NULL, remainder INTEGER NOT NULL,
        PRIMARY KEY(year,owner_type,owner,activity))""")
    key = (owner_type,owner,activity)
    existing = db.execute("""SELECT units FROM economic_capacity_history
        WHERE year=? AND owner_type=? AND owner=? AND activity=?""", (year,*key)).fetchone()
    if existing:
        return existing[0]
    later = db.execute("""SELECT 1 FROM economic_capacity_history WHERE year>?
        AND owner_type=? AND owner=? AND activity=? LIMIT 1""", (year,*key)).fetchone()
    if later:
        raise ValueError('Cannot settle capacity before an existing later period')
    row = db.execute("""SELECT remainder FROM economic_capacity_carry
        WHERE owner_type=? AND owner=? AND activity=?""", key).fetchone()
    prior = row[0] if row else 0
    units, remainder = divmod(numerator+prior,DAYS_PER_YEAR)
    db.execute('INSERT INTO economic_capacity_history VALUES(?,?,?,?,?,?,?,?)',
               (year,*key,numerator,prior,units,remainder))
    db.execute("""INSERT INTO economic_capacity_carry VALUES(?,?,?,?)
        ON CONFLICT(owner_type,owner,activity) DO UPDATE SET remainder=excluded.remainder""",
        (*key,remainder))
    return units


def service_slots(db, year, people, activity, annual_units):
    """Return unused annual service places, weighted by elapsed availability.

    Consumers share an activity key when they draw from the same service
    budget. Returning a place does not consume it: only an actual fulfilled
    service calls record_service. Fractional capacity uses the common carry.
    """
    if type(annual_units) is not int or annual_units < 1:
        raise ValueError('Annual service capacity must be a positive integer')
    capture(db,year)
    db.execute("""CREATE TABLE IF NOT EXISTS economic_labor_services(
        year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
        activity TEXT NOT NULL, source_type TEXT NOT NULL, source_id INTEGER NOT NULL,
        PRIMARY KEY(year,activity,source_type,source_id))""")
    slots = []
    for person in dict.fromkeys(people):
        row = db.execute('''SELECT available_days FROM economic_labor_periods
            WHERE year=? AND person=?''',(year,person)).fetchone()
        if row is None:
            continue
        capacity = whole_capacity(db,year,'person',person,activity,row[0]*annual_units)
        used = db.execute('''SELECT count(*) FROM economic_labor_services
            WHERE year=? AND person=? AND activity=?''',(year,person,activity)).fetchone()[0]
        slots.append([person,max(0,capacity-used)])
    # Round-robin assignment avoids placing every patient with the first healer.
    result = []
    while any(remaining for _,remaining in slots):
        for slot in slots:
            if slot[1]:
                result.append(slot[0])
                slot[1] -= 1
    return result


def record_service(db, year, person, activity, source_type, source_id):
    """Record a fulfilled service in the caller's settlement transaction."""
    db.execute('INSERT INTO economic_labor_services VALUES(?,?,?,?,?)',
               (year,person,activity,source_type,source_id))


def inspect_person(db, person):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='economic_labor_periods'").fetchone():
        return
    for year,profession,reserved,available in db.execute('''SELECT year,profession,
            reserved_days,available_days FROM economic_labor_periods WHERE person=?
            ORDER BY year DESC LIMIT 10''',(person,)):
        print(f'  Labor {year} | {profession} | reserved {reserved} days | available {available} days')
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='economic_labor_services'").fetchone():
        for year,activity,count in db.execute('''SELECT year,activity,count(*)
                FROM economic_labor_services WHERE person=? GROUP BY year,activity
                ORDER BY year DESC,activity LIMIT 10''',(person,)):
            print(f'  Service {year} | {activity}: {count} fulfilled')
