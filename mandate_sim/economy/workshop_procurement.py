"""Guild purchasing for workshops that lack ingredients for their next production run."""

from mandate_sim.economy import markets, workshops
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE workshop_requisitions(
    id INTEGER PRIMARY KEY, workshop INTEGER NOT NULL REFERENCES artisan_shops(id),
    guild INTEGER NOT NULL REFERENCES guilds(id), product TEXT NOT NULL,
    opened INTEGER NOT NULL, expires INTEGER NOT NULL,
    requested INTEGER NOT NULL CHECK(requested>0), bought INTEGER NOT NULL DEFAULT 0,
    spent INTEGER NOT NULL DEFAULT 0 CHECK(spent>=0), closed INTEGER,
    outcome TEXT CHECK(outcome IN ('filled','supplied locally','expired','cancelled')),
    CHECK(bought BETWEEN 0 AND requested), CHECK(expires>=opened),
    CHECK((closed IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX pending_workshop_supply ON workshop_requisitions(workshop,product) WHERE closed IS NULL;
CREATE INDEX workshop_supply_queue ON workshop_requisitions(opened,id) WHERE closed IS NULL;
CREATE TABLE workshop_supply_purchases(
    requisition INTEGER NOT NULL REFERENCES workshop_requisitions(id), year INTEGER NOT NULL,
    supplier INTEGER NOT NULL REFERENCES settlements(id), quantity INTEGER NOT NULL CHECK(quantity>0),
    unit_price INTEGER NOT NULL CHECK(unit_price>0),
    PRIMARY KEY(requisition,year)
);
"""


CRAFTS = {craft.name: craft for craft in workshops.CRAFTS}


def request(db, year):
    """Request.

    Parameters: db, year.
    """
    eligible = db.execute('''SELECT
        a.id,
        a.settlement,
        a.craft,
        a.capacity,
        m.guild
    FROM artisan_shops a
        JOIN settlements s ON s.id=a.settlement JOIN guild_members m ON m.person=a.owner AND m.left IS NULL
        JOIN guilds g ON g.id=m.guild AND g.settlement=a.settlement
        WHERE a.closed IS NULL AND a.founded<? AND s.shortage=0 AND g.closed IS NULL
          AND NOT EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=a.id AND c.ended IS NULL)
          AND g.profession='artisan' AND g.treasury>=15
          AND EXISTS (SELECT 1 FROM roads r WHERE r.first=s.id OR r.second=s.id)
        ORDER BY a.id''', (year,)).fetchall()
    for shop, town, kind, capacity, guild in eligible:
        craft = CRAFTS[kind]
        stock = dict(db.execute('SELECT product,units FROM craft_stock WHERE settlement=?', (town,)))
        demand = db.execute('SELECT desired FROM goods_prices WHERE settlement=? AND product=? AND year=?',
                            (town, craft.product, year)).fetchone()
        if not demand or stock.get(craft.product, 0) >= demand[0]:
            continue
        batches = min(capacity, max(
            1, (demand[0] - stock.get(craft.product, 0) + craft.yield_units - 1) // craft.yield_units))
        for product, units in craft.ingredients:
            missing = min(24, batches * units - stock.get(product, 0))
            if missing > 0:
                db.execute('''INSERT INTO workshop_requisitions(workshop,guild,product,opened,expires,requested)
                    VALUES(?,?,?,?,?,?) ON CONFLICT(workshop,product) WHERE closed IS NULL DO NOTHING''',
                           (shop, guild, product, year, year + 3, missing))


def suppliers(db, routes, town, year, product, quantity, budget):
    """Suppliers.

    Parameters: db, routes, town, year, product, quantity, budget.
    """
    options = []
    for neighbor, load, toll in routes.get(town, ()):
        stock = db.execute('''SELECT c.units,s.population,coalesce(p.price,3) FROM craft_stock c
            JOIN settlements s ON s.id=c.settlement JOIN settlement_economy e ON e.settlement=s.id
            LEFT JOIN goods_prices p ON p.settlement=s.id AND p.product=c.product AND p.year=?
            WHERE s.id=? AND c.product=? AND s.shortage=0''', (year - 1, neighbor, product)).fetchone()
        if stock is None or load <= 0:
            continue
        units, population, price = stock
        price += toll
        filling = min(quantity, load, max(0, units - max(4, population // 120)), budget // price)
        if filling > 0:
            options.append((filling, price, neighbor))
    return min(options, key=lambda offer: (-offer[0], offer[1], offer[2]), default=None)


def purchase(db, identity, year, guild, town, product, supplier, quantity, price):
    """Purchase.

    Parameters: db, identity, year, guild, town, product, supplier, quantity, price.
    """
    cost = quantity * price
    if not workshops.adjust(db, supplier, product, -quantity) or not workshops.adjust(db, town, product, quantity):
        raise RuntimeError(f'Workshop requisition #{identity} could not move recorded stock')
    db.execute('UPDATE guilds SET treasury=treasury-? WHERE id=?', (cost, guild))
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (cost, supplier))
    db.execute('INSERT INTO workshop_supply_purchases VALUES(?,?,?,?,?)',
               (identity, year, supplier, quantity, price))
    db.execute('UPDATE workshop_requisitions SET bought=bought+?,spent=spent+? WHERE id=?',
               (quantity, cost, identity))
    record(db, year, 'workshop_supplies_purchased', None,
           f'Requisition #{identity} bought {quantity} {product} from settlement #{supplier} for #{town}')


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    queue = db.execute('''SELECT q.id,q.guild,a.settlement,q.product,q.requested-q.bought,q.expires,
        a.closed,g.closed,s.shortage,a.craft
        FROM workshop_requisitions q JOIN artisan_shops a ON a.id=q.workshop
        JOIN guilds g ON g.id=q.guild JOIN settlements s ON s.id=a.settlement
        WHERE q.closed IS NULL AND q.opened<? AND NOT EXISTS (
            SELECT 1 FROM workshop_supply_purchases p WHERE p.requisition=q.id AND p.year=?)
          AND NOT EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=a.id AND c.ended IS NULL)
        ORDER BY q.opened,q.id''', (year, year)).fetchall()
    if not queue:
        return
    routes = markets.corridors(db, year)
    for identity, guild, town, product, left, expires, shop_closed, guild_closed, shortage, kind in queue:
        if shop_closed is not None or guild_closed is not None:
            outcome = 'cancelled'
        elif year > expires:
            outcome = 'expired'
        elif shortage:
            continue
        else:
            stock = db.execute(
                'SELECT units FROM craft_stock WHERE settlement=? AND product=?', (town, product)).fetchone()
            if stock is None:
                continue
            if stock[0] >= dict(CRAFTS[kind].ingredients)[product] + left:
                db.execute("UPDATE workshop_requisitions SET closed=?,outcome='supplied locally' WHERE id=?",
                           (year, identity))
                continue
            funds = db.execute('SELECT treasury FROM guilds WHERE id=?', (guild,)).fetchone()[0]
            offer = suppliers(db, routes, town, year, product, left, max(0, (funds - 8) // 2))
            if offer is None:
                continue
            amount, price, seller = offer
            purchase(db, identity, year, guild, town, product, seller, amount, price)
            if amount < left:
                continue
            outcome = 'filled'
        db.execute('UPDATE workshop_requisitions SET closed=?,outcome=? WHERE id=?',
                   (year, outcome, identity))


def inspect(db, shop, page=1):
    """Inspect.

    Parameters: db, shop, page.
    """
    if page < 1 or page > 1000000:
        raise ValueError('Invalid page')
    orders = db.execute('''SELECT
        year,
        product,
        units,
        operator,
        operator_certainty
    FROM workshop_orders WHERE shop=? ORDER BY year DESC LIMIT 16 OFFSET ?''',
                        (shop, (page - 1) * 15)).fetchall()
    if not orders:
        print('No production orders on this page.')
    for year, product, units, operator, certainty in orders[:15]:
        maker = f'artisan #{operator}' if operator is not None else 'unknown artisan'
        print(f'Year {year} | produced {units} {product} | {maker} ({certainty})')
        for material, quantity, site, input_certainty in db.execute('''SELECT
            material,
            units,
            source_settlement,
            certainty
        FROM workshop_order_inputs WHERE shop=? AND year=? ORDER BY line''', (shop, year)):
            print(f'  {material} x{quantity} from settlement #{site} ({input_certainty})')
    if len(orders) > 15:
        print(f'More production orders on page {page+1}.')
    requisitions = db.execute('''SELECT
        id,
        product,
        opened,
        requested,
        bought,
        spent,
        outcome
    FROM workshop_requisitions WHERE workshop=? ORDER BY opened DESC,id DESC LIMIT 16 OFFSET ?''',
                              (shop, (page - 1) * 15)).fetchall()
    if not requisitions:
        print('No supply requisitions on this page.')
    for identity, product, year, requested, bought, spent, outcome in requisitions[:15]:
        print(f'Requisition #{identity} | year {year} | {product} | {bought}/{requested} bought'
              f' | {spent} funds | {outcome or "pending"}')
        for purchase_year, supplier, quantity, price in db.execute('''SELECT
            year,
            supplier,
            quantity,
            unit_price
        FROM workshop_supply_purchases WHERE requisition=? ORDER BY year,supplier''', (identity,)):
            print(f'  Purchase year {purchase_year}: {quantity} from settlement #{supplier} '
                  f'at {price} each')
    if len(requisitions) > 15:
        print(f'More supply requisitions on page {page+1}.')
