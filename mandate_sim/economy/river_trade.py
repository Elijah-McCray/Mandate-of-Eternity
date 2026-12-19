"""River docks and cargo shipments with in-transit stock and escrow."""

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE TABLE river_docks(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id), built INTEGER NOT NULL,
    condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    service INTEGER NOT NULL CHECK(service>0), closed INTEGER
);
CREATE TABLE river_shipments(
    id INTEGER PRIMARY KEY, buyer INTEGER NOT NULL REFERENCES river_docks(settlement),
    seller INTEGER NOT NULL REFERENCES river_docks(settlement), product TEXT NOT NULL,
    sent INTEGER NOT NULL, due INTEGER NOT NULL, loaded INTEGER NOT NULL CHECK(loaded>0),
    afloat INTEGER NOT NULL CHECK(afloat BETWEEN 0 AND loaded), unit_price INTEGER NOT NULL CHECK(unit_price>0),
    escrow INTEGER NOT NULL CHECK(escrow>=0), delays INTEGER NOT NULL DEFAULT 0,
    closed INTEGER, result TEXT CHECK(result IN ('arrived','returned','lost')), CHECK(buyer<>seller)
);
CREATE UNIQUE INDEX open_river_lane ON river_shipments(buyer,seller,product) WHERE closed IS NULL;
CREATE INDEX river_arrival_due ON river_shipments(due,id) WHERE closed IS NULL;
CREATE TABLE river_cargo_events(
    shipment INTEGER NOT NULL REFERENCES river_shipments(id), year INTEGER NOT NULL,
    event TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>=0), payment INTEGER NOT NULL CHECK(payment>=0),
    PRIMARY KEY(shipment,year,event)
);
"""


PRICES = {'grain': 1, 'wood': 2, 'clay': 2, 'fiber': 3, 'cloth': 5}


def stock_change(db, home, product, delta):
    """Stock change.

    Parameters: db, home, product, delta.
    """
    if product == 'grain':
        return db.execute('UPDATE settlements SET food=food+? WHERE id=? AND food+?>=0',
                          (delta, home, delta)).rowcount == 1
    return adjust(db, home, product, delta)


def build(db, year):
    """Build.

    Parameters: db, year.
    """
    towns = db.execute('''SELECT s.id,e.tools,e.treasury,h.outflow+h.inflow
        FROM settlements s JOIN settlement_economy e ON e.settlement=s.id JOIN water_years h ON h.settlement=s.id
        JOIN councils c ON c.settlement=s.id WHERE h.year=? AND s.population>=120 AND s.shortage=0
          AND (c.policy='roads' OR s.terrain IN ('river valley','wetland'))
          AND h.outflow+h.inflow>=15 AND e.tools>=10 AND e.treasury>=30 AND (s.id+?)%5=0
          AND NOT EXISTS (SELECT 1 FROM river_docks d WHERE d.settlement=s.id)
        ORDER BY s.id''', (year, year)).fetchall()
    for town, tools, funds, flow in towns:
        db.execute(
            'UPDATE settlement_economy SET tools=tools-8,treasury=treasury-20 WHERE settlement=?', (town,))
        db.execute('INSERT INTO river_docks VALUES(?,?,75,?,NULL)',
                   (town, year, min(35, 8 + flow // 18)))
        record(db, year, 'river_dock_built', None, f'Settlement #{town} opened a river dock')


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        d.settlement,
        d.condition,
        d.closed,
        g.kind,
        g.intensity
    FROM river_docks d LEFT JOIN climate_years y ON y.settlement=d.settlement AND y.year=?
        LEFT JOIN disasters g ON g.id=y.disaster WHERE d.built<? ORDER BY d.settlement''', (year, year)).fetchall()
    for town, condition, closed, disaster, intensity in rows:
        if disaster == 'flood':
            condition = max(0, condition - 4 - intensity // 12)
        elif closed is None:
            condition = max(0, condition - 2)
        if condition < 55 and db.execute('''UPDATE settlement_economy SET tools=tools-3,treasury=treasury-5
            WHERE settlement=? AND tools>=3 AND treasury>=5''', (town,)).rowcount:
            condition = min(100, condition + 23)
        if condition < 12 and closed is None:
            closed = year
            record(db, year, 'river_dock_closed', None,
                   f'River dock in settlement #{town} closed for repairs')
        elif closed is not None and condition >= 32:
            closed = None
            record(db, year, 'river_dock_reopened', None,
                   f'River dock in settlement #{town} reopened')
        db.execute('UPDATE river_docks SET condition=?,closed=? WHERE settlement=?',
                   (condition, closed, town))


def reserve(db, year, buyer, seller, product, quantity):
    """Reserve.

    Parameters: db, year, buyer, seller, product, quantity.
    """
    price = PRICES[product]
    cost = quantity * price
    paid = db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                      (cost, buyer, cost)).rowcount
    if not paid:
        return None
    if not stock_change(db, seller, product, -quantity):
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (cost, buyer))
        return None
    shipment = db.execute('''INSERT INTO river_shipments(buyer,seller,product,sent,due,loaded,afloat,unit_price,escrow)
        VALUES(?,?,?,?,?,?,?,?,?)''', (buyer, seller, product, year, year + 1, quantity, quantity, price, cost)).lastrowid
    db.execute("INSERT INTO river_cargo_events VALUES(?,?,'loaded',?,0)", (shipment, year, quantity))
    record(db, year, 'river_cargo_loaded', None,
           f'River shipment #{shipment} carried {quantity} {product} from #{seller} to #{buyer}')
    return shipment


def routes(db, year):
    """Routes.

    Parameters: db, year.
    """
    return db.execute('''SELECT
        c.settlement,
        c.downstream,
        u.service,
        d.service,
        w.outflow
    FROM catchments c JOIN river_docks u ON u.settlement=c.settlement AND u.closed IS NULL
        JOIN river_docks d ON d.settlement=c.downstream AND d.closed IS NULL
        JOIN water_years w ON w.settlement=c.settlement AND w.year=? AND w.outflow>=14
        LEFT JOIN regional_relations r ON r.first=min(c.settlement,c.downstream)
           AND r.second=max(c.settlement,c.downstream)
        WHERE coalesce(r.trust,36)>=34 ORDER BY c.settlement''', (year,)).fetchall()


def offers(db, town):
    """Offers.

    Parameters: db, town.
    """
    population, food, treasury = db.execute('''SELECT
        s.population,
        s.food,
        e.treasury
    FROM settlements s
        JOIN settlement_economy e ON e.settlement=s.id WHERE s.id=?''', (town,)).fetchone()
    goods = dict(db.execute('SELECT product,units FROM craft_stock WHERE settlement=?', (town,)))
    goods['grain'] = food
    target = {name: max(4, population // 85) for name in PRICES}
    target['grain'] = max(8, population // 4)
    return goods, target, treasury


def dispatch(db, year):
    """Dispatch.

    Parameters: db, year.
    """
    for upper, lower, from_slots, to_slots, flow in routes(db, year):
        if (upper + year) % 2:
            continue
        seller, buyer = upper, lower
        available, merch_reserve, _ = offers(db, seller)
        stock, equilibrium, budget = offers(db, buyer)
        for product, price in PRICES.items():
            excess = available.get(product, 0) - merch_reserve[product]
            deficit = equilibrium[product] - stock.get(product, 0)
            quantity = min(from_slots, to_slots, flow // 3, excess,
                           deficit, budget // max(2, price * 2))
            if quantity < 3 or db.execute('''SELECT 1 FROM river_shipments WHERE buyer=? AND seller=?
                AND product=? AND closed IS NULL''', (buyer, seller, product)).fetchone():
                continue
            if reserve(db, year, buyer, seller, product, quantity):
                break


def close(db, year, shipment, buyer, seller, product, cargo, price, reserve_funds, result):
    """Close.

    Parameters: db, year, shipment, buyer, seller, product, cargo, price, reserve_funds, result.
    """
    destination = buyer if result == 'arrived' else seller
    if cargo and not stock_change(db, destination, product, cargo):
        raise ValueError(f'Could not unload shipment #{shipment}.')
    pay = cargo * price if result == 'arrived' else 0
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (pay, seller))
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
               (reserve_funds - pay, buyer))
    db.execute('UPDATE river_shipments SET closed=?,result=?,afloat=?,escrow=0 WHERE id=?',
               (year, result, cargo, shipment))
    db.execute('INSERT INTO river_cargo_events VALUES(?,?,?,?,?)',
               (shipment, year, result, cargo, pay))
    record(db, year, 'river_cargo_' + result, None,
           f'River shipment #{shipment} {result} with {cargo} {product}')


def arrive(world, year):
    """Arrive.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    shipments = db.execute('''SELECT r.id,r.buyer,r.seller,r.product,r.afloat,r.unit_price,r.escrow,r.delays,
        d.closed,coalesce(h.outflow,0),coalesce(x.intensity,0)
        FROM river_shipments r JOIN river_docks d ON d.settlement=r.buyer
        LEFT JOIN water_years h ON h.settlement=r.seller AND h.year=?
        LEFT JOIN climate_years c ON c.settlement=r.seller AND c.year=?
        LEFT JOIN disasters x ON x.id=c.disaster AND x.kind='flood'
        WHERE r.closed IS NULL AND r.due<=? ORDER BY r.id''', (year, year, year)).fetchall()
    for shipment, buyer, seller, product, cargo, price, reserve_funds, delays, closed, flow, flood in shipments:
        if flood >= 46 and rng_for(seed, 'river-cargo', shipment, year).randrange(3) == 0:
            damaged = min(cargo, max(1, cargo * flood // 180))
            cargo -= damaged
            db.execute('UPDATE river_shipments SET afloat=? WHERE id=?', (cargo, shipment))
            db.execute("INSERT INTO river_cargo_events VALUES(?,?,'water damage',?,0)",
                       (shipment, year, damaged))
        if cargo == 0:
            close(db, year, shipment, buyer, seller, product, cargo, price, reserve_funds, 'lost')
        elif closed is None and flow >= 12:
            close(db, year, shipment, buyer, seller, product,
                  cargo, price, reserve_funds, 'arrived')
        elif delays >= 2:
            close(db, year, shipment, buyer, seller, product,
                  cargo, price, reserve_funds, 'returned')
        else:
            db.execute('UPDATE river_shipments SET delays=delays+1,due=? WHERE id=?',
                       (year + 1, shipment))
            db.execute("INSERT INTO river_cargo_events VALUES(?,?,'delayed',?,0)",
                       (shipment, year, cargo))


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    dock = db.execute(
        'SELECT built,condition,service,closed FROM river_docks WHERE settlement=?', (sid,)).fetchone()
    if dock:
        print(f'Dock | built {dock[0]} | condition {dock[1]} | service {dock[2]}' +
              (f' | closed {dock[3]}' if dock[3] else ''))
    for identity, buyer, seller, product, quantity, sent, result in db.execute('''SELECT
        id,
        buyer,
        seller,
        product,
        loaded,
        sent,
        result
    FROM river_shipments WHERE buyer=? OR seller=? ORDER BY sent DESC,id DESC LIMIT 25''', (sid, sid)):
        print(
            f'River shipment #{identity} | #{seller} to #{buyer} | {quantity} {product} | sent {sent} | {result or "afloat"}')
