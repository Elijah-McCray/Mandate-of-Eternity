"""Household workshops, physical stock, and civic contracts with escrow."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import labor_capacity


SCHEMA = """
CREATE TABLE household_trades(
    id INTEGER PRIMARY KEY, household INTEGER NOT NULL REFERENCES households(id),
    proprietor INTEGER NOT NULL REFERENCES people(id), settlement INTEGER NOT NULL REFERENCES settlements(id),
    craft TEXT NOT NULL, opened INTEGER NOT NULL, closed INTEGER,
    level INTEGER NOT NULL CHECK(level BETWEEN 1 AND 5)
);
CREATE UNIQUE INDEX open_household_trade ON household_trades(household) WHERE closed IS NULL;
CREATE INDEX trade_location ON household_trades(settlement,craft) WHERE closed IS NULL;
CREATE TABLE household_trade_stock(
    trade INTEGER NOT NULL REFERENCES household_trades(id), product TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>=0), PRIMARY KEY(trade,product)
);
CREATE TABLE trade_production(
    trade INTEGER NOT NULL REFERENCES household_trades(id), year INTEGER NOT NULL,
    product TEXT NOT NULL, units INTEGER NOT NULL CHECK(units>0), expense INTEGER NOT NULL CHECK(expense>=0),
    PRIMARY KEY(trade,year)
);
CREATE TABLE local_contracts(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), trade INTEGER NOT NULL REFERENCES household_trades(id),
    product TEXT NOT NULL, placed INTEGER NOT NULL, due INTEGER NOT NULL,
    units INTEGER NOT NULL CHECK(units>0), delivered INTEGER NOT NULL DEFAULT 0,
    unit_price INTEGER NOT NULL CHECK(unit_price>0), reserve INTEGER NOT NULL CHECK(reserve>=0),
    ended INTEGER, result TEXT CHECK(result IN ('fulfilled','partial','cancelled')),
    CHECK(delivered BETWEEN 0 AND units), CHECK(reserve=(units-delivered)*unit_price OR ended IS NOT NULL)
);
CREATE UNIQUE INDEX open_contract_for_trade ON local_contracts(trade) WHERE ended IS NULL;
CREATE INDEX local_contract_due ON local_contracts(due,id) WHERE ended IS NULL;
CREATE TABLE contract_deliveries(
    contract INTEGER NOT NULL REFERENCES local_contracts(id), year INTEGER NOT NULL,
    units INTEGER NOT NULL CHECK(units>0), paid INTEGER NOT NULL CHECK(paid>0), PRIMARY KEY(contract,year)
);
"""


@dataclass(frozen=True)
class Trade:
    """Trade data and behavior."""
    name: str
    product: str
    inputs: tuple
    output: int
    startup: int


TRADES = {
    trade.name: trade for trade in (
        Trade('home loom', 'cloth', (('fiber', 2),), 2, 7),
        Trade('family kiln', 'ceramics', (('clay', 3), ('wood', 1)), 3, 8),
        Trade('paper making', 'paper', (('fiber', 1), ('wood', 2)), 3, 10),
        Trade('joinery', 'fittings', (('wood', 3), ('resin', 1)), 2, 11),
    )
}
PRIORITY = {'granaries': 'ceramics', 'clinics': 'cloth', 'workshops': 'fittings', 'roads': 'paper'}


def shop_stock(db, identity, product, amount):
    """Shop stock.

    Parameters: db, identity, product, amount.
    """
    if amount > 0:
        db.execute('''INSERT INTO household_trade_stock VALUES(?,?,?)
            ON CONFLICT(trade,product) DO UPDATE SET amount=household_trade_stock.amount+excluded.amount''',
                   (identity, product, amount))
    elif amount < 0:
        if not db.execute('''UPDATE household_trade_stock SET amount=amount+?
            WHERE trade=? AND product=? AND amount>=?''', (amount, identity, product, -amount)).rowcount:
            raise ValueError(f'Insufficient {product} in household trade #{identity}.')


def plans(db, year, sid):
    """Plans.

    Parameters: db, year, sid.
    """
    data = {product: (price, available, desired) for product, price, available, desired in db.execute('''SELECT
        product,
        price,
        available,
        desired
    FROM goods_prices WHERE settlement=? AND year=?''', (sid, year))}
    return sorted(TRADES.values(), key=lambda trade: (
        data.get(trade.product, (2, 0, 0))[2] - data.get(trade.product, (2, 0, 0))[1],
        data.get(trade.product, (2, 0, 0))[0], -trade.startup), reverse=True)


def charter(db, year):
    """Charter.

    Parameters: db, year.
    """
    towns = db.execute('''SELECT
        s.id,
        s.population
    FROM settlements s
        WHERE s.population>=65 AND s.shortage=0 AND (s.id+?)%3=0 ORDER BY s.id''', (year,)).fetchall()
    for sid, population in towns:
        shops = db.execute(
            'SELECT count(*) FROM household_trades WHERE settlement=? AND closed IS NULL', (sid,)).fetchone()[0]
        if shops >= max(2, min(12, population // 95)):
            continue
        for craft in plans(db, year, sid):
            owner = db.execute('''SELECT h.id,p.id,coalesce(x.score,0) FROM households h
                JOIN people p ON p.id=h.steward JOIN professions f ON f.person=p.id
                LEFT JOIN vocational_expertise x ON x.person=p.id AND x.trade='artisan'
                WHERE h.home=? AND h.dissolved IS NULL AND p.death IS NULL AND p.birth BETWEEN ?-66 AND ?-22
                    AND h.savings>=? AND (f.profession='artisan' OR x.score>=35)
                    AND NOT EXISTS (SELECT 1 FROM household_trades t WHERE t.household=h.id AND t.closed IS NULL)
                ORDER BY coalesce(x.score,0)+p.comprehension DESC,h.savings DESC,h.id LIMIT 1''',
                               (sid, year, year, craft.startup + 12)).fetchone()
            if not owner:
                continue
            household, proprietor, experience = owner
            db.execute('UPDATE households SET savings=savings-? WHERE id=?',
                       (craft.startup, household))
            identity = db.execute('''INSERT INTO household_trades(household,proprietor,settlement,craft,opened,level)
                VALUES(?,?,?,?,?,?)''', (household, proprietor, sid, craft.name, year, 1 + experience // 40)).lastrowid
            record(db, year, 'household_trade_opened', proprietor,
                   f'Opened household trade #{identity}: {craft.name}')
            break


def procure(db, sid, household, materials):
    """Procure.

    Parameters: db, sid, household, materials.
    """
    cost = 0
    for product, units in materials:
        row = db.execute('''SELECT c.units,coalesce((SELECT price FROM goods_prices p WHERE
            p.settlement=c.settlement AND p.product=c.product ORDER BY p.year DESC LIMIT 1),2)
            FROM craft_stock c WHERE c.settlement=? AND c.product=?''', (sid, product)).fetchone()
        if not row or row[0] < units:
            return None
        cost += units * row[1]
    payment = db.execute('UPDATE households SET savings=savings-? WHERE id=? AND savings>=?',
                         (cost, household, cost + 3)).rowcount
    if not payment:
        return None
    for product, units in materials:
        if not adjust(db, sid, product, -units):
            raise ValueError(f'Input stock changed while producing in settlement #{sid}.')
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (cost, sid))
    return cost


def produce(db, year):
    """Produce.

    Parameters: db, year.
    """
    active = db.execute('''SELECT
        t.id,
        t.household,
        t.settlement,
        t.craft,
        t.level,
        t.proprietor
    FROM household_trades t
        JOIN settlements s ON s.id=t.settlement WHERE t.closed IS NULL AND t.opened<? AND s.shortage=0
          AND NOT EXISTS(SELECT 1 FROM trade_production y WHERE y.trade=t.id AND y.year=?)
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=t.proprietor)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=t.proprietor AND i.resolved IS NULL)
        ORDER BY t.id''', (year, year)).fetchall()
    for identity, home, sid, name, level, proprietor in active:
        craft = TRADES[name]
        stock = db.execute('SELECT amount FROM household_trade_stock WHERE trade=? AND product=?',
                           (identity, craft.product)).fetchone()
        if stock and stock[0] >= 8 + level * 4:
            continue
        available = labor_capacity.service_slots(db, year, [proprietor],
                                                 'household trade production', 4)
        if not available:
            continue
        batches = min(2, 1 + level // 3)
        cost = procure(db, sid, home, tuple((material, amount * batches)
                       for material, amount in craft.inputs))
        if cost is None:
            continue
        made = craft.output * batches
        shop_stock(db, identity, craft.product, made)
        db.execute('INSERT INTO trade_production VALUES(?,?,?,?,?)',
                   (identity, year, craft.product, made, cost))
        labor_capacity.record_service(db, year, proprietor, 'household trade production',
                                      'household trade', identity, paid=True)


def cancel(db, identity, year, sid, reserved, delivered):
    """Cancel.

    Parameters: db, identity, year, sid, reserved, delivered.
    """
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (reserved, sid))
    result = 'partial' if delivered else 'cancelled'
    db.execute('UPDATE local_contracts SET reserve=0,ended=?,result=? WHERE id=?',
               (year, result, identity))


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        t.id,
        t.household,
        t.proprietor,
        t.settlement,
        h.steward,
        h.home,
        h.dissolved,
        p.death
    FROM household_trades t JOIN households h ON h.id=t.household JOIN people p ON p.id=t.proprietor
        WHERE t.closed IS NULL AND (h.dissolved IS NOT NULL OR h.home<>t.settlement OR p.death IS NOT NULL)
        ORDER BY t.id''').fetchall()
    for identity, household, owner, sid, steward, home, dissolved, death in rows:
        contract = db.execute('SELECT id,reserve,delivered FROM local_contracts WHERE trade=? AND ended IS NULL',
                              (identity,)).fetchone()
        if contract:
            cancel(db, contract[0], year, sid, contract[1], contract[2])
        eligible = steward and db.execute('SELECT 1 FROM professions WHERE person=? AND profession=?',
                                          (steward, 'artisan')).fetchone()
        if dissolved is None and (death is None or eligible):
            db.execute('UPDATE household_trades SET settlement=?,proprietor=? WHERE id=?',
                       (home, owner if death is None else steward, identity))
            record(db, year, 'household_trade_continued', owner if death is None else steward,
                   f'Household trade #{identity} continued in settlement #{home}')
            continue
        for product, amount in db.execute('SELECT product,amount FROM household_trade_stock WHERE trade=? AND amount>0',
                                          (identity,)).fetchall():
            if adjust(db, sid, product, amount):
                shop_stock(db, identity, product, -amount)
        db.execute('UPDATE household_trades SET closed=? WHERE id=?', (year, identity))
        record(db, year, 'household_trade_closed', owner, f'Household trade #{identity} closed')


def award(db, year):
    """Award.

    Parameters: db, year.
    """
    towns = db.execute('''SELECT
        s.id,
        c.policy,
        e.treasury
    FROM settlements s JOIN councils c ON c.settlement=s.id
        JOIN settlement_economy e ON e.settlement=s.id WHERE s.shortage=0 AND e.treasury>=18
            AND (s.id+?)%2=0 ORDER BY s.id''', (year,)).fetchall()
    for sid, policy, treasury in towns:
        product = PRIORITY[policy]
        price = db.execute('SELECT price FROM goods_prices WHERE settlement=? AND product=? AND year=?',
                           (sid, product, year)).fetchone()
        if not price:
            continue
        best = db.execute('''SELECT
            t.id,
            t.proprietor,
            u.amount
        FROM household_trades t
            JOIN household_trade_stock u ON u.trade=t.id AND u.product=?
            WHERE t.settlement=? AND t.closed IS NULL AND u.amount>=2
              AND NOT EXISTS (SELECT 1 FROM local_contracts c WHERE c.trade=t.id AND c.ended IS NULL)
            ORDER BY u.amount DESC,t.level DESC,t.id LIMIT 1''', (product, sid)).fetchone()
        if not best:
            continue
        unit_price = price[0] + 2
        need = min(8, max(3, best[2]), treasury // (unit_price * 3))
        if need < 2:
            continue
        cost = need * unit_price
        db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (cost, sid))
        identity = db.execute('''INSERT INTO local_contracts(settlement,trade,product,placed,due,units,unit_price,reserve)
            VALUES(?,?,?,?,?,?,?,?)''', (sid, best[0], product, year, year + 3, need, unit_price, cost)).lastrowid
        record(db, year, 'local_contract_awarded',
               best[1], f'Household trade #{best[0]} received contract #{identity} for {product}')


def deliver(db, year):
    """Deliver.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT c.id,c.settlement,c.trade,c.product,c.due,c.units,c.delivered,c.unit_price,c.reserve,
        t.household,coalesce(s.amount,0) FROM local_contracts c JOIN household_trades t ON t.id=c.trade
        LEFT JOIN household_trade_stock s ON s.trade=t.id AND s.product=c.product
        WHERE c.ended IS NULL AND c.placed<? ORDER BY c.id''', (year,)).fetchall()
    for identity, sid, trade, product, due, units, done, unit_price, reserve, home, stock in rows:
        amount = min(units - done, stock)
        if amount and adjust(db, sid, product, amount):
            cash = amount * unit_price
            shop_stock(db, trade, product, -amount)
            db.execute('UPDATE households SET savings=savings+? WHERE id=?', (cash, home))
            db.execute('INSERT INTO contract_deliveries VALUES(?,?,?,?)',
                       (identity, year, amount, cash))
            done += amount
            reserve -= cash
            db.execute('UPDATE local_contracts SET reserve=?,delivered=? WHERE id=?',
                       (reserve, done, identity))
        if done == units:
            db.execute("UPDATE local_contracts SET ended=?,result='fulfilled' WHERE id=?",
                       (year, identity))
            db.execute('''UPDATE household_trades SET level=min(5,level+1) WHERE id=? AND
                (SELECT count(*) FROM local_contracts c WHERE c.trade=? AND c.result='fulfilled')%3=0''', (trade, trade))
        elif year >= due:
            cancel(db, identity, year, sid, reserve, done)


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    maintain(db, year)
    produce(db, year)
    deliver(db, year)
    award(db, year)
    charter(db, year)


def inspect(db, sid, household=None):
    """Inspect.

    Parameters: db, sid, household.
    """
    for identity, home, owner, craft, opened, level, closed in db.execute('''SELECT
        id,
        household,
        proprietor,
        craft,
        opened,
        level,
        closed
    FROM household_trades WHERE settlement=? AND (? IS NULL OR household=?)
        ORDER BY closed IS NOT NULL,opened DESC,id DESC LIMIT 35''', (sid, household, household)):
        print(f'Trade #{identity} | household #{home} | {craft} | owner #{owner} | level {level} | opened {opened}' +
              (f' | closed {closed}' if closed is not None else ''))
        for order, product, units, done, result in db.execute('''SELECT
            id,
            product,
            units,
            delivered,
            result
        FROM local_contracts
            WHERE trade=? ORDER BY placed DESC,id DESC LIMIT 5''', (identity,)):
            print(
                f'  Contract #{order} | {product} | {done}/{units} delivered | {result or "open"}')
