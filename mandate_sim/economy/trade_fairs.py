"""Festival stalls and retail exchange between connected towns."""

from collections import defaultdict

from mandate_sim.world.civilization import record
from mandate_sim.population.expertise import credit
from mandate_sim.economy.household_markets import local_price, receive
from mandate_sim.economy.household_trades import shop_stock


SCHEMA = """
CREATE TABLE trade_fairs(
    festival INTEGER PRIMARY KEY REFERENCES festivals(id), settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, stalls INTEGER NOT NULL, transactions INTEGER NOT NULL DEFAULT 0,
    sales INTEGER NOT NULL DEFAULT 0, rents INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE fair_stalls(
    festival INTEGER NOT NULL REFERENCES trade_fairs(festival), trade INTEGER NOT NULL REFERENCES household_trades(id),
    origin INTEGER NOT NULL REFERENCES settlements(id), product TEXT NOT NULL, stock INTEGER NOT NULL,
    sold INTEGER NOT NULL DEFAULT 0, rent INTEGER NOT NULL CHECK(rent>=0),
    PRIMARY KEY(festival,trade), CHECK(sold BETWEEN 0 AND stock)
);
CREATE TABLE fair_receipts(
    festival INTEGER NOT NULL, trade INTEGER NOT NULL, household INTEGER NOT NULL REFERENCES households(id),
    units INTEGER NOT NULL CHECK(units>0), payment INTEGER NOT NULL CHECK(payment>0),
    PRIMARY KEY(festival,trade,household), FOREIGN KEY(festival,trade) REFERENCES fair_stalls(festival,trade)
);
"""


def origins(db, home, year):
    """Origins.

    Parameters: db, home, year.
    """
    options = {home: 12}
    rows = db.execute('''SELECT CASE WHEN r.first=? THEN r.second ELSE r.first END,r.condition,
        p.trust,p.pact_since FROM roads r JOIN regional_relations p ON p.first=r.first AND p.second=r.second
        WHERE (r.first=? OR r.second=?) AND r.blocked_until<? AND r.condition>=30 AND p.trust>=42''',
                      (home, home, home, year))
    for sid, road, trust, pact in rows:
        options[sid] = max(2, min(10, road // 10 + (2 if pact is not None else 0)))
    return options


def vendors(db, year, home):
    """Vendors.

    Parameters: db, year, home.
    """
    sellers = []
    for origin, carry in sorted(origins(db, home, year).items()):
        rows = db.execute('''SELECT t.id,t.household,t.proprietor,s.product,s.amount,h.savings,
                coalesce((SELECT units-delivered FROM local_contracts c WHERE c.trade=t.id AND c.ended IS NULL),0)
            FROM household_trades t JOIN household_trade_stock s ON s.trade=t.id
            JOIN households h ON h.id=t.household JOIN people p ON p.id=t.proprietor
            WHERE t.settlement=? AND t.closed IS NULL AND h.dissolved IS NULL AND p.death IS NULL AND s.amount>=2
              AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=t.proprietor)
            ORDER BY t.level DESC,s.amount DESC,t.id LIMIT 5''', (origin,)).fetchall()
        for trade, household, owner, product, amount, savings, committed in rows:
            stock = min(carry, amount - committed)
            rent = 1 if origin == home else 2
            if stock >= 2 and savings >= rent + 2:
                sellers.append((trade, household, owner, origin, product, stock, rent))
    return sellers


def buyers(db, festival, year):
    """Buyers.

    Parameters: db, festival, year.
    """
    return db.execute('''SELECT DISTINCT h.id,p.home,h.savings FROM festival_attendance a
        JOIN people p ON p.id=a.person JOIN household_members m ON m.person=p.id AND m.departed IS NULL
        JOIN households h ON h.id=m.household WHERE a.festival=? AND h.savings>=12 AND h.dissolved IS NULL
        ORDER BY (h.id*199+?)%100003,h.id LIMIT 50''', (festival, year * 197)).fetchall()


def provision(db, year, home, festival, offerings):
    """Provision.

    Parameters: db, year, home, festival, offerings.
    """
    quoted = {}
    for trade, household, owner, origin, product, stock, rent in offerings:
        paid = db.execute('UPDATE households SET savings=savings-? WHERE id=? AND savings>=?',
                          (rent, household, rent + 2)).rowcount
        if not paid:
            continue
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (rent, home))
        db.execute('''INSERT INTO fair_stalls(festival,trade,origin,product,stock,rent)
            VALUES(?,?,?,?,?,?)''', (festival, trade, origin, product, stock, rent))
        price = local_price(db, home, product, year) + int(origin != home)
        quoted[trade] = [household, owner, product, stock, rent, price]
    return quoted


def choose(db, household, savings, quoted):
    """Choose.

    Parameters: db, household, savings, quoted.
    """
    own = {product: amount for product, amount in db.execute('SELECT product,units FROM household_goods WHERE household=?',
                                                             (household,))}
    offers = [
        (price, own.get(product, 0), trade)
        for trade, (vendor, _, product, stock, _, price) in quoted.items()
        if vendor != household and stock and own.get(product, 0) < 2 and savings >= price + 5
    ]
    return min(offers)[2] if offers else None


def sale(db, year, festival, trade, customer, offer):
    """Sale.

    Parameters: db, year, festival, trade, customer, offer.
    """
    household, owner, product, stock, rent, price = offer
    if not db.execute('UPDATE households SET savings=savings-? WHERE id=? AND savings>=?',
                      (price, customer, price + 5)).rowcount:
        return 0
    db.execute('UPDATE households SET savings=savings+? WHERE id=?', (price, household))
    shop_stock(db, trade, product, -1)
    receive(db, year, customer, product, 1)
    db.execute('INSERT INTO fair_receipts VALUES(?,?,?,1,?)', (festival, trade, customer, price))
    db.execute('UPDATE fair_stalls SET sold=sold+1 WHERE festival=? AND trade=?', (festival, trade))
    offer[3] -= 1
    return price


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    festivals = db.execute('''SELECT
        f.id,
        t.settlement,
        f.host
    FROM festivals f JOIN civic_traditions t ON t.id=f.tradition
        WHERE f.year=? AND f.success=1 AND t.kind IN ('artisans','harvest') ORDER BY f.id''', (year,)).fetchall()
    for festival, home, host in festivals:
        sellers = vendors(db, year, home)
        if not sellers:
            continue
        db.execute(
            'INSERT INTO trade_fairs(festival,settlement,year,stalls) VALUES(?,?,?,0)', (festival, home, year))
        quotes = provision(db, year, home, festival, sellers)
        count = 0
        turnover = 0
        by_owner = defaultdict(int)
        for buyer, _, savings in buyers(db, festival, year):
            chosen = choose(db, buyer, savings, quotes)
            if chosen is None:
                continue
            receipt = sale(db, year, festival, chosen, buyer, quotes[chosen])
            if receipt:
                turnover += receipt
                count += 1
                by_owner[quotes[chosen][1]] += 1
        for person, volume in sorted(by_owner.items()):
            credit(db, person, 'artisan', year, 'festival sales', min(6, volume + 1))
        db.execute('UPDATE trade_fairs SET stalls=?,transactions=?,sales=?,rents=? WHERE festival=?',
                   (len(quotes), count, turnover, sum(offer[4] for offer in quotes.values()), festival))
        if count:
            record(db, year, 'festival_market', host,
                   f'Fair #{festival} recorded {count} purchases in settlement #{home}')


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for festival, year, stalls, transactions, turnover, rents in db.execute('''SELECT
        festival,
        year,
        stalls,
        transactions,
        sales,
        rents
    FROM trade_fairs WHERE settlement=? ORDER BY year DESC,festival DESC LIMIT 18''', (sid,)):
        print(
            f'Fair #{festival} | year {year} | {stalls} stalls | {transactions} purchases | turnover {turnover} | rents {rents}')
