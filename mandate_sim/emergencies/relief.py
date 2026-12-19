"""Emergency declarations, paid grain procurement, and short-term shelter."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE emergencies(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    declared INTEGER NOT NULL, resolved INTEGER, reason TEXT NOT NULL,
    peak_shortage INTEGER NOT NULL CHECK(peak_shortage>=0)
);
CREATE UNIQUE INDEX current_emergency ON emergencies(settlement) WHERE resolved IS NULL;
CREATE TABLE emergency_orders(
    emergency INTEGER NOT NULL REFERENCES emergencies(id), supplier INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, grain INTEGER NOT NULL CHECK(grain>0), cost INTEGER NOT NULL CHECK(cost>=0),
    PRIMARY KEY(emergency,supplier,year)
);
CREATE TABLE emergency_shelter(
    emergency INTEGER NOT NULL REFERENCES emergencies(id), household INTEGER NOT NULL REFERENCES households(id),
    year INTEGER NOT NULL, people INTEGER NOT NULL CHECK(people>0), funds INTEGER NOT NULL CHECK(funds>0),
    PRIMARY KEY(emergency,household,year)
);
CREATE INDEX shelter_by_household ON emergency_shelter(household,year);
CREATE TABLE emergency_contributions(
    emergency INTEGER NOT NULL REFERENCES emergencies(id), league INTEGER NOT NULL REFERENCES federations(id),
    year INTEGER NOT NULL, funds INTEGER NOT NULL CHECK(funds>0), PRIMARY KEY(emergency,league,year)
);
"""


def declarations(db, year):
    """Declarations.

    Parameters: db, year.
    """
    active = db.execute('''SELECT
        s.id,
        s.population,
        s.shortage,
        d.kind,
        d.intensity,
        e.id,
        e.peak_shortage
    FROM settlements s LEFT JOIN climate_years w ON w.settlement=s.id AND w.year=?
        LEFT JOIN disasters d ON d.id=w.disaster
        LEFT JOIN emergencies e ON e.settlement=s.id AND e.resolved IS NULL ORDER BY s.id''', (year,)).fetchall()
    for sid, population, shortage, hazard, intensity, identity, peak in active:
        significant = shortage > max(7, population // 13) or (hazard and intensity >= 49)
        if significant and identity is None:
            reason = hazard if hazard and intensity >= 49 else 'food shortage'
            identity = db.execute('''INSERT INTO emergencies(settlement,declared,reason,peak_shortage)
                VALUES(?,?,?,?)''', (sid, year, reason, shortage)).lastrowid
            record(db, year, 'emergency_declared', None,
                   f'Settlement #{sid} declared emergency #{identity}: {reason}')
        elif significant and shortage > peak:
            db.execute('UPDATE emergencies SET peak_shortage=? WHERE id=?', (shortage, identity))
        elif identity is not None and not shortage and hazard is None:
            prior = db.execute('SELECT shortage FROM settlement_years WHERE settlement=? ORDER BY year DESC LIMIT 1',
                               (sid,)).fetchone()
            if prior and prior[0] == 0:
                db.execute('UPDATE emergencies SET resolved=? WHERE id=?', (year, identity))
                record(db, year, 'emergency_resolved', None,
                       f'Settlement #{sid} ended emergency #{identity}')


def shared_funds(db, year, identity, home, need):
    """Shared funds.

    Parameters: db, year, identity, home, need.
    """
    available = db.execute('''SELECT
        f.id,
        f.treasury
    FROM federation_members m JOIN federations f ON f.id=m.federation
        WHERE m.settlement=? AND m.left IS NULL AND f.dissolved IS NULL AND f.mandate='relief' ''', (home,)).fetchone()
    if not available:
        return 0
    league, cash = available
    contribution = min(need, max(0, cash // 4))
    if contribution:
        db.execute('UPDATE federations SET treasury=treasury-? WHERE id=?', (contribution, league))
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                   (contribution, home))
        db.execute('INSERT INTO emergency_contributions VALUES(?,?,?,?)',
                   (identity, league, year, contribution))
    return contribution


def suppliers(db, year, home):
    """Suppliers.

    Parameters: db, year, home.
    """
    return db.execute('''WITH links AS (
        SELECT CASE WHEN first=? THEN second ELSE first END AS peer,condition
        FROM roads WHERE (first=? OR second=?) AND blocked_until<? AND condition>=34
    )
    SELECT s.id,max(0,s.food-s.population/4),links.condition
    FROM links JOIN settlements s ON s.id=links.peer
    WHERE s.shortage=0 AND s.food>s.population/4 ORDER BY s.food-s.population/4 DESC,s.id''',
                      (home, home, home, year)).fetchall()


def procure(db, year):
    """Procure.

    Parameters: db, year.
    """
    for identity, home, need, treasury in db.execute('''SELECT
        e.id,
        e.settlement,
        s.shortage,
        g.treasury
    FROM emergencies e JOIN settlements s ON s.id=e.settlement
        JOIN settlement_economy g ON g.settlement=e.settlement
        WHERE e.resolved IS NULL AND s.shortage>0 ORDER BY s.shortage DESC,s.id''').fetchall():
        choices = suppliers(db, year, home)
        if not choices:
            continue
        budget = min(need, treasury // 4) + shared_funds(db, year, identity, home, need // 2)
        for supplier, stock, road in choices:
            amount = min(need, stock, budget, road * 2)
            if amount <= 0:
                break
            db.execute('UPDATE settlements SET food=food-? WHERE id=?', (amount, supplier))
            db.execute('UPDATE settlements SET shortage=shortage-? WHERE id=?', (amount, home))
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (amount, home))
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (amount, supplier))
            db.execute('INSERT INTO emergency_orders VALUES(?,?,?,?,?)',
                       (identity, supplier, year, amount, amount))
            record(db, year, 'emergency_grain', None,
                   f'Settlement #{home} purchased {amount} emergency grain from #{supplier}')
            need -= amount
            budget -= amount


def shelter(db, year):
    """Shelter.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity
    for identity, home, balance in db.execute('''SELECT
        a.id,
        a.settlement,
        e.treasury
    FROM emergencies a
        JOIN settlement_economy e ON e.settlement=a.settlement WHERE a.resolved IS NULL ORDER BY a.id''').fetchall():
        available = min(30, balance // 8)
        if available < 2:
            continue
        homes = db.execute('''SELECT h.id,count(m.person) FROM households h
            JOIN household_members m ON m.household=h.id AND m.departed IS NULL
            JOIN people p ON p.id=m.person WHERE h.home=? AND h.dissolved IS NULL AND h.savings<=8
            GROUP BY h.id HAVING min(?-p.birth)<=8 OR max(?-p.birth)>=70
            ORDER BY h.savings,min(?-p.birth),h.id LIMIT ?''', (home, year, year, year, available // 2)).fetchall()
        for hid, size in homes:
            if available < 2:
                break
            grant = min(available, max(2, size))
            candidates = [row[0] for row in db.execute('''SELECT p.id FROM people p
                JOIN professions f ON f.person=p.id
                WHERE p.home=? AND f.profession IN ('merchant','scribe','healer')
                  AND p.death IS NULL ORDER BY p.id''', (home,))]
            slots = labor_capacity.service_slots(db, year, candidates,
                                                 'emergency shelter service', 20)
            if not slots:
                continue
            worker = slots[0]
            labor_capacity.record_service(db, year, worker,
                                          'emergency shelter service', 'shelter',
                                          identity * 1000000 + hid, paid=True)
            available -= grant
            db.execute('INSERT INTO emergency_shelter VALUES(?,?,?,?,?)',
                       (identity, hid, year, size, grant))
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (grant, home))
            db.execute('UPDATE households SET savings=savings+? WHERE id=?', (grant, hid))
            db.execute('''INSERT INTO events(year,kind,person,detail)
                VALUES(?,?,?,?)''', (year, 'emergency_shelter_service', worker,
                                     f'Worker #{worker} arranged emergency shelter for household #{hid}'))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    declarations(db, year)
    procure(db, year)
    shelter(db, year)


def inspect(db, sid=None):
    """Inspect.

    Parameters: db, sid.
    """
    for identity, town, year, reason, ended, peak, grain, sheltered in db.execute('''SELECT e.id,e.settlement,e.declared,
        e.reason,e.resolved,e.peak_shortage,
        (SELECT coalesce(sum(o.grain),0) FROM emergency_orders o WHERE o.emergency=e.id),
        (SELECT coalesce(sum(h.people),0) FROM emergency_shelter h WHERE h.emergency=e.id)
        FROM emergencies e WHERE (? IS NULL OR e.settlement=?) ORDER BY e.declared DESC,e.id DESC LIMIT 30''',
                                                                                  (sid, sid)):
        print(f'Emergency #{identity} | settlement #{town} | {reason} in year {year} | peak shortage {peak:,} '
              f'| grain {grain:,} | shelter placements {sheltered:,}' +
              (f' | ended {ended}' if ended is not None else ''))
