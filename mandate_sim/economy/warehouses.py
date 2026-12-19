"""Regional depots that preserve craft stock and dispatch relief shipments."""

from mandate_sim.world.civilization import record
from mandate_sim.economy.workshops import adjust as craft_adjust
from mandate_sim.economy import spatial_storage
from mandate_sim.economy import depot_capacity, labor_capacity


SCHEMA = """
CREATE TABLE regional_depots(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id), established INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0), condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    keeper INTEGER REFERENCES people(id)
);
CREATE TABLE depot_cargo(
    settlement INTEGER NOT NULL REFERENCES regional_depots(settlement), product TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>=0), PRIMARY KEY(settlement,product)
);
CREATE TABLE depot_ledger(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES regional_depots(settlement),
    product TEXT NOT NULL, year INTEGER NOT NULL, amount INTEGER NOT NULL CHECK(amount<>0),
    cause TEXT NOT NULL
);
CREATE INDEX depot_entries ON depot_ledger(settlement,product,year DESC);
CREATE TABLE depot_relief(
    id INTEGER PRIMARY KEY, depot INTEGER NOT NULL REFERENCES regional_depots(settlement),
    recipient INTEGER NOT NULL REFERENCES settlements(id), product TEXT NOT NULL,
    year INTEGER NOT NULL, volume INTEGER NOT NULL CHECK(volume>0),
    payment INTEGER NOT NULL CHECK(payment>=0), UNIQUE(depot,recipient,product,year),
    CHECK(depot<>recipient)
);
"""


CATALOG = ('cloth', 'wood', 'ceramics', 'fittings', 'paper')


def shelf(db, sid, product, amount, year, cause):
    """Shelf.

    Parameters: db, sid, product, amount, year, cause.
    """
    if amount > 0:
        db.execute('''INSERT INTO depot_cargo VALUES(?,?,?) ON CONFLICT(settlement,product) DO UPDATE
            SET amount=depot_cargo.amount+excluded.amount''', (sid, product, amount))
    elif amount < 0:
        if not db.execute('''UPDATE depot_cargo SET amount=amount+? WHERE settlement=? AND product=? AND amount>=?''',
                          (amount, sid, product, -amount)).rowcount:
            return False
    else:
        return False
    db.execute('''INSERT INTO depot_ledger(settlement,product,year,amount,cause) VALUES(?,?,?,?,?)''',
               (sid, product, year, amount, cause))
    return True


def recruit(db, year, home):
    """Recruit.

    Parameters: db, year, home.
    """
    result = db.execute('''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND p.birth BETWEEN ?-68 AND ?-22
          AND f.profession IN ('merchant','scribe') AND NOT EXISTS (
              SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i
              WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY f.qualified DESC,p.comprehension+p.loyalty DESC,p.id LIMIT 1''', (home, year, year)).fetchone()
    return result[0] if result else None


def construct(db, year):
    """Construct.

    Parameters: db, year.
    """
    towns = db.execute('''SELECT
        s.id,
        s.population,
        e.infrastructure
    FROM settlements s
        JOIN settlement_economy e ON e.settlement=s.id JOIN councils c ON c.settlement=s.id
        WHERE s.population>=150 AND s.shortage=0 AND e.infrastructure>=15 AND e.tools>=9 AND e.treasury>=28
          AND (c.policy IN ('roads','workshops') OR EXISTS (
              SELECT 1 FROM river_docks d WHERE d.settlement=s.id AND d.closed IS NULL))
          AND (s.id+?)%4=0 AND NOT EXISTS (SELECT 1 FROM regional_depots w WHERE w.settlement=s.id)
        ORDER BY s.id''', (year,)).fetchall()
    for sid, population, works in towns:
        keeper = recruit(db, year, sid)
        if keeper is None or not craft_adjust(db, sid, 'wood', -4):
            continue
        db.execute(
            'UPDATE settlement_economy SET tools=tools-6,treasury=treasury-20 WHERE settlement=?', (sid,))
        db.execute('INSERT INTO regional_depots VALUES(?,?,?,?,?)',
                   (sid, year, max(20, population // 4), 75, keeper))
        record(db, year, 'depot_built', keeper, f'Opened a warehouse in settlement #{sid}')


def stewardship(db, year):
    """Stewardship.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT d.settlement,d.condition,d.keeper,p.death,p.home,s.shortage,coalesce(w.damage,0)
        FROM regional_depots d LEFT JOIN people p ON p.id=d.keeper JOIN settlements s ON s.id=d.settlement
        LEFT JOIN climate_years w ON w.settlement=s.id AND w.year=? WHERE d.established<? ORDER BY d.settlement''',
                      (year, year)).fetchall()
    for sid, condition, keeper, death, home, shortage, damage in rows:
        unavailable = keeper is not None and db.execute('''SELECT 1 FROM away_residents
            WHERE person=? UNION SELECT 1 FROM illness_episodes
            WHERE person=? AND resolved IS NULL''', (keeper, keeper)).fetchone()
        if keeper is None or death is not None or home != sid or unavailable:
            keeper = recruit(db, year, sid)
        staffed = keeper is not None and bool(labor_capacity.service_slots(
            db, year, [keeper], 'depot stewardship', 12))
        condition = max(0, condition - 2 - damage - int(not staffed) * 2)
        if staffed and condition < 62 and shortage == 0 and craft_adjust(db, sid, 'wood', -2):
            condition = min(100, condition + 13)
        if condition < 40:
            for product, volume in db.execute('SELECT product,amount FROM depot_cargo WHERE settlement=? AND amount>0',
                                              (sid,)).fetchall():
                loss = min(volume, volume * (40 - condition) // 95)
                if loss:
                    shelf(db, sid, product, -loss, year, 'storage loss')
        db.execute('UPDATE regional_depots SET condition=?,keeper=? WHERE settlement=?',
                   (condition, keeper, sid))
        if staffed:
            labor_capacity.record_service(db, year, keeper, 'depot stewardship',
                                          'regional depot', sid)


def depot_neighbors(db, sid, year, product):
    """Depot neighbors.

    Parameters: db, sid, year, product.
    """
    return db.execute('''SELECT other.id,d.condition,p.desired-p.available,e.treasury FROM roads d
        JOIN settlements other ON other.id=CASE WHEN d.first=? THEN d.second ELSE d.first END
        JOIN goods_prices p ON p.settlement=other.id AND p.year=? AND p.product=?
        JOIN settlement_economy e ON e.settlement=other.id
        WHERE (d.first=? OR d.second=?) AND d.blocked_until<? AND d.condition>=29
          AND p.desired>p.available AND other.shortage>0
        ORDER BY p.desired-p.available DESC,d.condition DESC,other.id''', (sid, year, product, sid, sid, year)).fetchall()


def distribute(db, year, sid):
    """Distribute.

    Parameters: db, year, sid.
    """
    rows = db.execute(
        'SELECT product,amount FROM depot_cargo WHERE settlement=? AND amount>=3 ORDER BY product', (sid,)).fetchall()
    for product, volume in rows:
        for recipient, roads, need, cash in depot_neighbors(db, sid, year, product):
            count = min(volume // 2, max(2, roads // 9), need, cash // 3)
            if count < 2:
                continue
            if not shelf(db, sid, product, -count, year, 'regional relief'):
                break
            if not craft_adjust(db, recipient, product, count):
                raise ValueError(f'No receiving inventory for settlement #{recipient}.')
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (count, recipient))
            db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (count, sid))
            db.execute('''INSERT INTO depot_relief(depot,recipient,product,year,volume,payment)
                VALUES(?,?,?,?,?,?)''', (sid, recipient, product, year, count, count))
            break


def operate(db, year):
    """Operate.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        w.settlement,
        w.condition,
        w.capacity,
        s.population,
        s.shortage
    FROM regional_depots w
        JOIN settlements s ON s.id=w.settlement ORDER BY w.settlement''').fetchall()
    for sid, condition, capacity, population, shortage in rows:
        keeper = db.execute(
            'SELECT keeper FROM regional_depots WHERE settlement=?', (sid,)).fetchone()[0]
        staffed = keeper is not None and bool(db.execute('''SELECT 1 FROM economic_labor_services
            WHERE year=? AND person=? AND activity='depot stewardship'
              AND source_type='regional depot' AND source_id=?''', (year, keeper, sid)).fetchone())
        # A newly opened depot has not passed through annual stewardship yet.
        if keeper is not None and not staffed and year == db.execute(
                'SELECT established FROM regional_depots WHERE settlement=?', (sid,)).fetchone()[0]:
            if labor_capacity.service_slots(db, year, [keeper], 'depot stewardship', 12):
                labor_capacity.record_service(db, year, keeper, 'depot stewardship',
                                              'regional depot', sid)
                staffed = True
        extra = spatial_storage.equip(db, sid, year) if staffed and condition >= 25 else 0
        depot_capacity.settle(db, sid, year, capacity + extra, condition, shelf, craft_adjust)
        if not staffed or condition < 25:
            continue
        if not shortage:
            distribute(db, year, sid)
        storage = dict(db.execute(
            'SELECT product,amount FROM depot_cargo WHERE settlement=?', (sid,)))
        free = max(0, capacity + extra - sum(storage.values()))
        keep = max(3, population // 48)
        for product in CATALOG:
            town = db.execute(
                'SELECT units FROM craft_stock WHERE settlement=? AND product=?', (sid, product)).fetchone()
            if not town:
                continue
            amount = town[0]
            if amount < keep // 2:
                released = min(storage.get(product, 0), keep - amount, max(2, condition // 8))
                if shelf(db, sid, product, -released, year, 'market release'):
                    if not craft_adjust(db, sid, product, released):
                        raise ValueError(f'No market inventory for settlement #{sid}.')
                    free += released
            elif amount > keep * 2 and free and not shortage:
                deposit = min(free, max(2, condition // 10), (amount - keep) // 3)
                if deposit and craft_adjust(db, sid, product, -deposit):
                    shelf(db, sid, product, deposit, year, 'stored from market')
                    free -= deposit


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    construct(db, year)
    stewardship(db, year)
    operate(db, year)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    row = db.execute(
        'SELECT established,capacity,condition,keeper FROM regional_depots WHERE settlement=?', (sid,)).fetchone()
    if not row:
        print('No regional depot in that settlement.')
        return
    print(
        f'Warehouse | established {row[0]} | capacity {row[1]} | condition {row[2]} | keeper #{row[3]}')
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='economic_labor_services'").fetchone():
        for year, person in db.execute('''SELECT
            year,
            person
        FROM economic_labor_services
            WHERE activity='depot stewardship' AND source_type='regional depot' AND source_id=?
            ORDER BY year DESC LIMIT 5''', (sid,)):
            print(f'  Stewardship {year} | keeper #{person}')
    for product, stock in db.execute('SELECT product,amount FROM depot_cargo WHERE settlement=? ORDER BY product', (sid,)):
        print(f'  {product} | {stock} stored')
    for year, recipient, product, volume in db.execute('''SELECT
        year,
        recipient,
        product,
        volume
    FROM depot_relief
        WHERE depot=? ORDER BY year DESC,id DESC LIMIT 15''', (sid,)):
        print(f'  Year {year} | sent {volume} {product} to settlement #{recipient}')
