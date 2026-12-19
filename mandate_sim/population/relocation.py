"""Funded household relocation plans tied to work, lodging and road access."""

from mandate_sim.population.mobility import PRIORITIES, relocate_household
from mandate_sim.population import journey_supplies
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE relocation_plans(
    id INTEGER PRIMARY KEY, household INTEGER NOT NULL REFERENCES households(id),
    worker INTEGER NOT NULL REFERENCES people(id), origin INTEGER NOT NULL REFERENCES settlements(id),
    destination INTEGER NOT NULL REFERENCES settlements(id), profession TEXT NOT NULL,
    offered INTEGER NOT NULL, due INTEGER NOT NULL, expires INTEGER NOT NULL,
    stipend INTEGER NOT NULL CHECK(stipend>0),
    reserved INTEGER NOT NULL CHECK(reserved>0), closed INTEGER,
    outcome TEXT CHECK(outcome IN ('moved','withdrawn','expired')), reason TEXT,
    CHECK(origin<>destination), CHECK(expires>=due),
    CHECK((closed IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX current_relocation_plan ON relocation_plans(household) WHERE closed IS NULL;
CREATE INDEX relocation_due ON relocation_plans(due,id) WHERE closed IS NULL;
CREATE INDEX relocation_reservations ON relocation_plans(destination) WHERE closed IS NULL;
CREATE INDEX relocation_household_history ON relocation_plans(household,offered DESC);
"""


def destinations(db, year):
    """Destinations.

    Parameters: db, year.
    """
    return db.execute('''SELECT
        s.id,
        c.policy
    FROM settlements s JOIN councils c ON c.settlement=s.id
        JOIN settlement_economy e ON e.settlement=s.id JOIN settlement_lodging l ON l.settlement=s.id
        WHERE s.population>=80 AND s.shortage=0 AND s.food>=s.population/5
          AND min(l.beds,s.capacity)-s.population>=10 AND e.treasury>=24
          AND c.leader IS NOT NULL AND (s.id+?)%4=0
          AND NOT EXISTS (SELECT 1 FROM relocation_plans p WHERE p.destination=s.id AND p.offered>=?-3)
        ORDER BY s.id''', (year, year)).fetchall()


def origins(db, year, destination):
    """Origins.

    Parameters: db, year, destination.
    """
    return db.execute('''WITH neighbors AS (
        SELECT CASE WHEN first=? THEN second ELSE first END origin,condition FROM roads
        WHERE (first=? OR second=?) AND opened<=? AND condition>=45 AND blocked_until<?
    )
    SELECT s.id FROM neighbors n JOIN settlements s ON s.id=n.origin
    JOIN settlement_lodging l ON l.settlement=s.id
    WHERE s.population>=100 AND (s.shortage>0 OR s.population*100>=min(l.beds,s.capacity)*97)
    ORDER BY s.shortage DESC,n.condition DESC,s.id''',
                      (destination, destination, destination, year, year)).fetchall()


def applicants(db, year, origin, trade):
    """Applicants.

    Parameters: db, year, origin, trade.
    """
    return db.execute('''SELECT h.id,p.id,count(a.person) FROM households h
        JOIN people p ON p.id=h.steward JOIN professions f ON f.person=p.id
        JOIN household_members a ON a.household=h.id AND a.departed IS NULL
        WHERE h.home=? AND h.dissolved IS NULL AND p.death IS NULL AND f.profession=?
          AND NOT EXISTS (SELECT 1 FROM relocation_plans r WHERE r.household=h.id
              AND (r.closed IS NULL OR r.closed>=?-8))
          AND NOT EXISTS (SELECT 1 FROM household_moves x WHERE x.household=h.id AND x.year>=?-2)
          AND NOT EXISTS (SELECT 1 FROM evacuation_placements e WHERE e.household=h.id AND e.ended IS NULL)
          AND NOT EXISTS (SELECT 1 FROM household_members m WHERE m.household=h.id AND m.departed IS NULL
              AND (EXISTS (SELECT 1 FROM away_residents x WHERE x.person=m.person)
                OR EXISTS (SELECT 1 FROM councils c WHERE c.leader=m.person)))
        GROUP BY h.id ORDER BY f.qualified DESC,p.ambition DESC,h.savings,h.id LIMIT 12''',
                      (origin, trade, year, year)).fetchall()


def available_beds(db, destination, excluding=None):
    """Available beds.

    Parameters: db, destination, excluding.
    """
    row = db.execute('''SELECT min(l.beds,s.capacity)-s.population-coalesce((
        SELECT sum(p.reserved) FROM relocation_plans p
        WHERE p.destination=s.id AND p.closed IS NULL AND (? IS NULL OR p.id<>?)),0)
        FROM settlements s JOIN settlement_lodging l ON l.settlement=s.id
        WHERE s.id=? AND s.shortage=0 AND s.food>=s.population/5
          AND NOT EXISTS (SELECT 1 FROM disasters d WHERE d.settlement=s.id AND d.resolved IS NULL)''',
                     (excluding, excluding, destination)).fetchone()
    return max(0, row[0]) if row is not None else 0


def offer(db, year, destination, origin, trade, hid, worker, size):
    """Offer.

    Parameters: db, year, destination, origin, trade, hid, worker, size.
    """
    stipend = 4 + size * 2
    if not db.execute('''UPDATE settlement_economy SET treasury=treasury-?
        WHERE settlement=? AND treasury>=?''', (stipend, destination, stipend + 10)).rowcount:
        return False
    identity = db.execute('''INSERT INTO relocation_plans(household,worker,origin,destination,profession,
        offered,due,expires,stipend,reserved) VALUES(?,?,?,?,?,?,?,?,?,?)''',
                          (hid, worker, origin, destination, trade, year, year + 1, year + 3, stipend, size)).lastrowid
    journey_supplies.pack(db, year, identity, destination, size)
    record(db, year, 'relocation_planned', worker,
           f'Household #{hid} reserved {size} places through relocation plan #{identity} to settlement #{destination}')
    return True


def commission(db, year):
    """Commission.

    Parameters: db, year.
    """
    for destination, policy in destinations(db, year):
        trade = PRIORITIES[policy]
        room = available_beds(db, destination)
        for (origin,) in origins(db, year, destination):
            household = next((row for row in applicants(
                db, year, origin, trade) if row[2] <= room), None)
            if household is not None and offer(db, year, destination, origin, trade, *household):
                break


def validate(db, hid, worker, origin, trade):
    """Validate.

    Parameters: db, hid, worker, origin, trade.
    """
    return db.execute('''SELECT 1 FROM households h JOIN people p ON p.id=?
        JOIN professions f ON f.person=p.id
        WHERE h.id=? AND h.home=? AND h.dissolved IS NULL AND p.death IS NULL AND p.home=h.home
          AND f.profession=? AND EXISTS (SELECT 1 FROM household_members m
            WHERE m.household=h.id AND m.person=p.id AND m.departed IS NULL)''',
                      (worker, hid, origin, trade)).fetchone() is not None


def ready(db, year, hid, origin, destination):
    """Ready.

    Parameters: db, year, hid, origin, destination.
    """
    road = db.execute('''SELECT 1 FROM roads WHERE first=min(?,?) AND second=max(?,?)
        AND opened<=? AND blocked_until<? AND condition>=35''',
                      (origin, destination, origin, destination, year, year)).fetchone()
    if road is None:
        return 0
    return db.execute('''SELECT count(*) FROM household_members m JOIN people p ON p.id=m.person
        WHERE m.household=? AND m.departed IS NULL AND NOT EXISTS (
            SELECT 1 FROM household_members a JOIN people x ON x.id=a.person
            WHERE a.household=m.household AND a.departed IS NULL AND (x.death IS NOT NULL OR x.home<>?
                OR EXISTS (SELECT 1 FROM away_residents t WHERE t.person=x.id)
                OR EXISTS (SELECT 1 FROM councils c WHERE c.leader=x.id)))
          AND NOT EXISTS (SELECT 1 FROM household_moves r WHERE r.household=m.household AND r.year=?)
          AND NOT EXISTS (SELECT 1 FROM evacuation_placements e WHERE e.household=m.household AND e.ended IS NULL)''',
                      (hid, origin, year)).fetchone()[0]


def close(db, year, identity, worker, outcome, reason):
    """Close.

    Parameters: db, year, identity, worker, outcome, reason.
    """
    db.execute('UPDATE relocation_plans SET closed=?,outcome=?,reason=? WHERE id=?',
               (year, outcome, reason, identity))
    record(db, year, 'relocation_' + outcome, worker,
           f'Relocation plan #{identity} {outcome}: {reason}')


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    plans = db.execute('''SELECT
        id,
        household,
        worker,
        origin,
        destination,
        profession,
        expires,
        stipend
    FROM relocation_plans WHERE closed IS NULL AND due<=? ORDER BY due,id''', (year,)).fetchall()
    for identity, hid, worker, origin, destination, trade, expires, stipend in plans:
        if not validate(db, hid, worker, origin, trade):
            reason = 'household or trade changed'
            outcome = 'withdrawn'
        elif year > expires:
            reason = 'safe travel or lodging did not become available'
            outcome = 'expired'
        else:
            size = ready(db, year, hid, origin, destination)
            if not size or size > available_beds(db, destination, identity):
                continue
            if not journey_supplies.pack(db, year, identity, destination, size):
                continue
            relocate_household(db, hid, origin, destination, year,
                               size, 'planned household relocation')
            db.execute('UPDATE households SET savings=savings+? WHERE id=?', (stipend, hid))
            journey_supplies.settle(db, year, identity, destination, size)
            close(db, year, identity, worker, 'moved',
                  f'{size} residents arrived in settlement #{destination}')
            continue
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                   (stipend, destination))
        journey_supplies.settle(db, year, identity, destination, 0)
        close(db, year, identity, worker, outcome, reason)


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    settle(db, year)
    commission(db, year)


def inspect(db, hid):
    """Inspect.

    Parameters: db, hid.
    """
    for identity, worker, origin, destination, trade, offered, due, expires, stipend, reserved, outcome, reason in db.execute('''SELECT
        id,
        worker,
        origin,
        destination,
        profession,
        offered,
        due,
        expires,
        stipend,
        reserved,
        outcome,
        reason
    FROM relocation_plans WHERE household=? ORDER BY offered DESC,id DESC LIMIT 20''', (hid,)):
        status = f'{outcome} ({reason})' if outcome else f'planned for year {due}, expires after {expires}'
        print(f'Plan #{identity} | year {offered} | #{origin} to #{destination} | {trade} #{worker}'
              f' | {reserved} places, stipend {stipend} | {status}')
        journey_supplies.inspect(db, identity)
