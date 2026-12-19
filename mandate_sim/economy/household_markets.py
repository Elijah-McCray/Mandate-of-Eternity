"""Local retail, household goods, and the effects of domestic supplies."""

from dataclasses import dataclass

from mandate_sim.economy.household_trades import shop_stock
from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE TABLE household_goods(
    household INTEGER NOT NULL REFERENCES households(id), product TEXT NOT NULL,
    units INTEGER NOT NULL CHECK(units>=0), received INTEGER NOT NULL,
    PRIMARY KEY(household,product)
);
CREATE TABLE household_purchases(
    id INTEGER PRIMARY KEY, buyer INTEGER NOT NULL REFERENCES households(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), seller INTEGER REFERENCES household_trades(id),
    product TEXT NOT NULL, year INTEGER NOT NULL, units INTEGER NOT NULL CHECK(units>0),
    cost INTEGER NOT NULL CHECK(cost>0)
);
CREATE INDEX purchases_by_household ON household_purchases(buyer,year DESC,id DESC);
CREATE TABLE household_goods_use(
    household INTEGER NOT NULL REFERENCES households(id), product TEXT NOT NULL, year INTEGER NOT NULL,
    units INTEGER NOT NULL CHECK(units>0), purpose TEXT NOT NULL, PRIMARY KEY(household,product,year)
);
"""


@dataclass(frozen=True)
class Good:
    """Good data and behavior."""
    name: str
    minimum: int
    purpose: str


GOODS = {
    good.name: good for good in (
        Good('cloth', 1, 'cold-weather care'),
        Good('ceramics', 1, 'household storage'),
        Good('paper', 1, 'home study'),
        Good('fittings', 1, 'household upkeep'),
    )
}


def local_price(db, sid, product, year):
    """Local price.

    Parameters: db, sid, product, year.
    """
    row = db.execute('''SELECT price FROM goods_prices WHERE settlement=? AND product=? AND year<=?
        ORDER BY year DESC LIMIT 1''', (sid, product, year)).fetchone()
    return max(1, row[0]) if row else 3


def vendor(db, sid, home, product):
    """Vendor.

    Parameters: db, sid, home, product.
    """
    return db.execute('''SELECT
        t.id,
        t.household,
        p.amount
    FROM household_trades t
        JOIN household_trade_stock p ON p.trade=t.id AND p.product=?
        WHERE t.settlement=? AND t.household<>? AND t.closed IS NULL AND p.amount>0
          AND NOT EXISTS (SELECT 1 FROM local_contracts c WHERE c.trade=t.id AND c.ended IS NULL
                            AND p.amount<=c.units-c.delivered)
        ORDER BY t.level DESC,p.amount DESC,t.id LIMIT 1''', (product, sid, home)).fetchone()


def receive(db, year, home, product, quantity):
    """Receive.

    Parameters: db, year, home, product, quantity.
    """
    db.execute('''INSERT INTO household_goods VALUES(?,?,?,?)
        ON CONFLICT(household,product) DO UPDATE SET units=household_goods.units+excluded.units,
            received=excluded.received''', (home, product, quantity, year))


def purchase(db, year, home, sid, product, amount):
    """Purchase.

    Parameters: db, year, home, sid, product, amount.
    """
    seller = vendor(db, sid, home, product)
    price = local_price(db, sid, product, year)
    if seller:
        trade, recipient, stock = seller
        amount = min(amount, stock)
    else:
        trade = None
        recipient = None
        supply = db.execute(
            'SELECT units FROM craft_stock WHERE settlement=? AND product=?', (sid, product)).fetchone()
        if not supply or supply[0] <= 4:
            return False
        amount = min(amount, supply[0] - 4)
        price += 1
    cost = amount * price
    deducted = db.execute('UPDATE households SET savings=savings-? WHERE id=? AND savings>=?',
                          (cost, home, cost + 6)).rowcount
    if not deducted:
        return False
    if trade:
        shop_stock(db, trade, product, -amount)
        db.execute('UPDATE households SET savings=savings+? WHERE id=?', (cost, recipient))
    else:
        if not adjust(db, sid, product, -amount):
            raise ValueError(f'Retail stock is missing from settlement #{sid}.')
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (cost, sid))
    receive(db, year, home, product, amount)
    db.execute('''INSERT INTO household_purchases(buyer,settlement,seller,product,year,units,cost)
        VALUES(?,?,?,?,?,?,?)''', (home, sid, trade, product, year, amount, cost))
    return True


def preferred(db, sid, home, savings, population, year):
    """Preferred.

    Parameters: db, sid, home, savings, population, year.
    """
    temperature = db.execute(
        'SELECT temperature FROM town_climate WHERE settlement=?', (sid,)).fetchone()
    preferred_goods = ['ceramics', 'fittings', 'cloth', 'paper']
    if temperature and temperature[0] < 43:
        preferred_goods.insert(0, 'cloth')
    if db.execute('''SELECT 1 FROM household_members m JOIN school_enrollment e ON e.person=m.person
        WHERE m.household=? AND m.departed IS NULL AND e.departed IS NULL''', (home,)).fetchone():
        preferred_goods.insert(0, 'paper')
    if population >= 4 and savings >= 32:
        preferred_goods.insert(0, 'ceramics')
    for product in dict.fromkeys(preferred_goods):
        stored = db.execute(
            'SELECT units FROM household_goods WHERE household=? AND product=?', (home, product)).fetchone()
        if stored and stored[0] >= GOODS[product].minimum:
            continue
        if purchase(db, year, home, sid, product, 1):
            return


def shoppers(db, year):
    """Shoppers.

    Parameters: db, year.
    """
    homes = db.execute('''SELECT h.id,h.home,h.savings,count(m.person) FROM households h
        JOIN household_members m ON m.household=h.id AND m.departed IS NULL
        JOIN settlements s ON s.id=h.home WHERE h.dissolved IS NULL AND h.steward IS NOT NULL
            AND h.savings>=11 AND s.shortage=0 AND (h.id*97+?)%11=0
        GROUP BY h.id ORDER BY h.id''', (year,)).fetchall()
    for identity, sid, savings, pop in homes:
        preferred(db, sid, identity, savings, pop, year)


def use(db, year):
    """Use.

    Parameters: db, year.
    """
    goods = db.execute('''SELECT
        b.household,
        b.product,
        h.home
    FROM household_goods b
        JOIN households h ON h.id=b.household WHERE b.units>0 AND h.dissolved IS NULL
         AND (b.household+?)%4=0 ORDER BY b.household,b.product''', (year,)).fetchall()
    for home, product, sid in goods:
        effect = GOODS[product]
        if product == 'paper':
            pupil = db.execute('''SELECT e.person FROM school_enrollment e JOIN household_members m ON m.person=e.person
                WHERE m.household=? AND m.departed IS NULL AND e.departed IS NULL
                ORDER BY e.learning,e.person LIMIT 1''', (home,)).fetchone()
            if not pupil:
                continue
            db.execute(
                'UPDATE school_enrollment SET learning=learning+4 WHERE person=? AND departed IS NULL', (pupil[0],))
        elif product == 'cloth':
            if not db.execute('SELECT 1 FROM town_climate WHERE settlement=? AND temperature<45', (sid,)).fetchone():
                continue
        elif product == 'ceramics':
            if not db.execute('SELECT 1 FROM settlements WHERE id=? AND shortage=0', (sid,)).fetchone():
                continue
        else:
            trade = db.execute('SELECT id FROM household_trades WHERE household=? AND closed IS NULL AND level<5',
                               (home,)).fetchone()
            if not trade:
                continue
            db.execute('UPDATE household_trades SET level=level+1 WHERE id=?', (trade[0],))
        db.execute(
            'UPDATE household_goods SET units=units-1 WHERE household=? AND product=?', (home, product))
        db.execute('INSERT INTO household_goods_use VALUES(?,?,?,1,?)',
                   (home, product, year, effect.purpose))


def salvage(db):
    """Salvage.

    Parameters: db.
    """
    rows = db.execute('''SELECT
        g.household,
        g.product,
        g.units,
        h.home
    FROM household_goods g
        JOIN households h ON h.id=g.household WHERE h.dissolved IS NOT NULL AND g.units>0''').fetchall()
    for household, product, units, sid in rows:
        if adjust(db, sid, product, units):
            db.execute('UPDATE household_goods SET units=0 WHERE household=? AND product=?',
                       (household, product))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    salvage(db)
    shoppers(db, year)


def inspect(db, hid):
    """Inspect.

    Parameters: db, hid.
    """
    for product, units, year in db.execute('SELECT product,units,received FROM household_goods WHERE household=? ORDER BY product',
                                           (hid,)):
        print(f'{product} | {units} stored | most recent purchase {year}')
    for year, product, units, cost, seller in db.execute('''SELECT
        year,
        product,
        units,
        cost,
        seller
    FROM household_purchases
        WHERE buyer=? ORDER BY year DESC,id DESC LIMIT 25''', (hid,)):
        print(f'Year {year} | bought {units} {product} for {cost} coins' +
              (f' from trade #{seller}' if seller is not None else ' at market'))
