"""Scarcity pricing and regional trade for manufactured goods."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import commission_demand, goods_shipments


SCHEMA = """
CREATE TABLE goods_prices(
    settlement INTEGER NOT NULL REFERENCES settlements(id), product TEXT NOT NULL,
    year INTEGER NOT NULL, price INTEGER NOT NULL CHECK(price>0),
    available INTEGER NOT NULL CHECK(available>=0), desired INTEGER NOT NULL CHECK(desired>=0),
    PRIMARY KEY(settlement,product,year)
);
CREATE TABLE goods_trade(
    id INTEGER PRIMARY KEY, year INTEGER NOT NULL, product TEXT NOT NULL,
    buyer INTEGER NOT NULL REFERENCES settlements(id), seller INTEGER NOT NULL REFERENCES settlements(id),
    units INTEGER NOT NULL CHECK(units>0), price INTEGER NOT NULL CHECK(price>0), toll INTEGER NOT NULL,
    CHECK(buyer<>seller), UNIQUE(year,product,buyer,seller)
);
CREATE INDEX goods_trade_by_buyer ON goods_trade(buyer,year);
CREATE INDEX goods_trade_by_seller ON goods_trade(seller,year);
"""


@dataclass(frozen=True)
class Product:
    """Product data and behavior."""
    name: str
    base: int
    demand_divisor: int
    reserve: int


PRODUCTS = (
    Product('paper', 4, 120, 4), Product('ceramics', 3, 100, 5), Product('cloth', 4, 85, 5),
    Product('resin', 5, 160, 3), Product('fittings', 6, 150, 4), Product('fiber', 2, 95, 7),
    Product('wood', 2, 85, 7), Product('clay', 2, 110, 6),
)


def price_for(product, available, desired, previous):
    """Price for.

    Parameters: product, available, desired, previous.
    """
    if available < desired:
        gap = desired - available
        raw = product.base + min(product.base * 2, gap * product.base // max(1, desired))
    else:
        raw = max(1, product.base - (available - desired) * product.base // max(1, available * 2))
    return max(1, (raw * 2 + previous) // 3 if previous else raw)


def demand(db):
    """Demand.

    Parameters: db.
    """
    markets = {}
    for sid, product, stock, population, policy, shortage in db.execute('''SELECT
        c.settlement,
        c.product,
        c.units,
        s.population,
        p.policy,
        s.shortage
    FROM craft_stock c JOIN settlements s ON s.id=c.settlement
        JOIN councils p ON p.settlement=s.id WHERE s.population>=30 ORDER BY c.settlement,c.product'''):
        markets.setdefault(sid, {})[product] = (stock, population, policy, shortage)
    return markets


def quote(db, year):
    """Quote.

    Parameters: db, year.
    """
    supply = demand(db)
    prior = {(sid, kind): price for sid, kind, price in db.execute(
        'SELECT settlement,product,price FROM goods_prices WHERE year=?', (year - 1,))}
    prices = {}
    pressure = []
    for sid, goods in supply.items():
        commission_needs = commission_demand.priorities(db, sid, year)
        for product in PRODUCTS:
            available, pop, policy, shortage = goods[product.name]
            wanted = max(product.reserve, pop // product.demand_divisor)
            if product.name == 'paper' and policy == 'workshops':
                wanted += max(2, wanted // 3)
            elif product.name == 'cloth' and policy == 'clinics':
                wanted += max(2, wanted // 4)
            if shortage and product.name in ('wood', 'ceramics'):
                wanted += max(2, wanted // 5)
            deficit = commission_needs.get(product.name, 0)
            if deficit:
                applied = min(deficit, max(2, wanted // 2))
                wanted += applied
                pressure.append((sid, product.name, year, deficit, applied))
            price = price_for(product, available, wanted, prior.get((sid, product.name)))
            prices[(sid, product.name)] = [available, wanted, price]
    db.executemany('INSERT INTO goods_prices VALUES(?,?,?,?,?,?)',
                   ((sid, kind, year, price, stock, wanted) for (sid, kind), (stock, wanted, price) in prices.items()))
    db.executemany('INSERT INTO commission_market_pressure VALUES(?,?,?,?,?)', pressure)
    return prices


def corridors(db, year):
    """Corridors.

    Parameters: db, year.
    """
    neighbors = {}
    for first, second, road, trust, pact, accord in db.execute('''SELECT r.first,r.second,r.condition,
        coalesce(d.trust,36),d.pact_since,coalesce(t.condition,'')
        FROM roads r LEFT JOIN regional_relations d
            ON d.first=r.first AND d.second=r.second
        LEFT JOIN federation_members a ON a.settlement=r.first AND a.left IS NULL
        LEFT JOIN federation_members b ON b.settlement=r.second AND b.left IS NULL
        LEFT JOIN league_accords t ON t.first=min(a.federation,b.federation)
            AND t.second=max(a.federation,b.federation) AND t.ended IS NULL
        WHERE r.blocked_until<? AND r.condition>=26 ORDER BY r.first,r.second''', (year,)):
        charge = 0 if pact is not None or accord == 'open markets' else 1
        allowance = max(3, road // 8 + trust // 18) + (3 if accord == 'open markets' else 0)
        neighbors.setdefault(first, []).append((second, allowance, charge))
        neighbors.setdefault(second, []).append((first, allowance, charge))
    return neighbors


def exchange(db, year, prices):
    """Exchange.

    Parameters: db, year, prices.
    """
    routes = corridors(db, year)
    incoming = goods_shipments.incoming(db)
    balances = dict(db.execute('SELECT settlement,treasury FROM settlement_economy'))
    urgent = {(site, product) for site, product in db.execute(
        'SELECT settlement,product FROM commission_market_pressure WHERE year=?', (year,))}
    for buyer in sorted(routes):
        for product in PRODUCTS:
            key = (buyer, product.name)
            if key not in prices or ((buyer + year) % 2 and key not in urgent):
                continue
            stock, desired, bid = prices[key]
            if stock + incoming.get(key, 0) >= desired or balances[buyer] < bid * 2:
                continue
            offers = []
            for seller, max_load, toll in routes[buyer]:
                source = prices.get((seller, product.name))
                if not source:
                    continue
                on_hand, keep, asking = source
                if on_hand > keep and asking + toll <= bid:
                    offers.append((asking, toll, -max_load, seller, min(max_load, on_hand - keep)))
            for asking, toll, _, seller, surplus in sorted(offers):
                price = asking + toll
                units = min(desired - prices[key][0] - incoming.get(key,
                            0), surplus, balances[buyer] // price)
                if units <= 0:
                    break
                if not goods_shipments.reserve(db, year, buyer, seller, product.name, units, asking, toll):
                    continue
                incoming[key] = incoming.get(key, 0) + units
                prices[(seller, product.name)][0] -= units
                balances[buyer] -= units * price


def move_stock(db, year, buyer, seller, product, units, price, toll):
    """Move stock.

    Parameters: db, year, buyer, seller, product, units, price, toll.
    """
    if not adjust(db, seller, product, -units) or not adjust(db, buyer, product, units):
        raise ValueError(f'Unable to move {product} inventory between settlements.')
    payment = units * (price + toll)
    db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (payment, buyer))
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (payment, seller))
    db.execute('''INSERT INTO goods_trade(year,product,buyer,seller,units,price,toll)
        VALUES(?,?,?,?,?,?,?)''', (year, product, buyer, seller, units, price, toll))
    if units >= 8:
        record(db, year, 'manufactured_goods_trade', None,
               f'#{buyer} bought {units} {product} from #{seller}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    goods_shipments.advance(db, year)
    quotes = quote(db, year)
    exchange(db, year, quotes)


def inspect(db, sid, year):
    """Inspect.

    Parameters: db, sid, year.
    """
    for kind, price, stock, desired in db.execute('''SELECT
        product,
        price,
        available,
        desired
    FROM goods_prices
        WHERE settlement=? AND year=(SELECT max(year) FROM goods_prices WHERE settlement=? AND year<=?)
        ORDER BY product''', (sid, sid, year)):
        print(f'{kind} | quote {price} coins | {stock:,} available | {desired:,} wanted')
    for year, kind, buyer, seller, quantity, price, toll in db.execute('''SELECT
        year,
        product,
        buyer,
        seller,
        units,
        price,
        toll
    FROM goods_trade WHERE buyer=? OR seller=? ORDER BY year DESC,id DESC LIMIT 20''', (sid, sid)):
        print(f'Year {year} | #{buyer} bought {quantity} {kind} from #{seller} at {price+toll} coins each')
