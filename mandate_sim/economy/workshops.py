"""Local craft supply chains, workshop capacity, and traceable output."""

from dataclasses import dataclass
from mandate_sim.economy import workshop_succession, labor_capacity
from mandate_sim.population import expertise
from mandate_sim.runtime import scheduler

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE craft_stock(
    settlement INTEGER NOT NULL REFERENCES settlements(id), product TEXT NOT NULL,
    units INTEGER NOT NULL CHECK(units>=0), PRIMARY KEY(settlement,product)
);
CREATE TABLE artisan_shops(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    owner INTEGER NOT NULL REFERENCES people(id), craft TEXT NOT NULL, founded INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0), closed INTEGER
);
CREATE UNIQUE INDEX working_artisan_shop ON artisan_shops(settlement,craft) WHERE closed IS NULL;
CREATE TABLE craft_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), product TEXT NOT NULL, year INTEGER NOT NULL,
    harvested INTEGER NOT NULL, produced INTEGER NOT NULL, stock INTEGER NOT NULL,
    PRIMARY KEY(settlement,product,year)
);
CREATE TABLE workshop_orders(
    shop INTEGER NOT NULL REFERENCES artisan_shops(id), year INTEGER NOT NULL,
    product TEXT NOT NULL, units INTEGER NOT NULL CHECK(units>0),
    operator INTEGER REFERENCES people(id),
    operator_certainty TEXT NOT NULL DEFAULT 'unknown'
        CHECK(operator_certainty IN ('recorded','reconstructed','unknown')),
    PRIMARY KEY(shop,year)
);
CREATE INDEX workshop_orders_operator ON workshop_orders(operator,year DESC) WHERE operator IS NOT NULL;
"""

INPUT_SCHEMA = """
CREATE TABLE workshop_order_inputs(
    shop INTEGER NOT NULL,
    year INTEGER NOT NULL,
    line INTEGER NOT NULL,
    material TEXT NOT NULL,
    units INTEGER NOT NULL CHECK(units>0),
    source_settlement INTEGER NOT NULL REFERENCES settlements(id),
    certainty TEXT NOT NULL CHECK(certainty IN ('recorded','reconstructed')),
    PRIMARY KEY(shop,year,line),
    FOREIGN KEY(shop,year) REFERENCES workshop_orders(shop,year)
);
CREATE INDEX workshop_input_sources ON workshop_order_inputs(source_settlement,material,year);
"""


@dataclass(frozen=True)
class Craft:
    """Craft data and behavior."""
    name: str
    product: str
    ingredients: tuple
    suitable: tuple
    yield_units: int
    capital: int


CRAFTS = (
    Craft('kiln', 'ceramics', (('clay', 3), ('wood', 1)), ('river valley', 'wetland'), 4, 12),
    Craft('weaving house', 'cloth', (('fiber', 3),), ('grassland', 'wetland'), 2, 10),
    Craft('papermill', 'paper', (('wood', 2), ('fiber', 1)), ('forest', 'river valley'), 5, 15),
    Craft('preserving shed', 'resin', (('wood', 2), ('clay', 1)), ('forest', 'highland'), 3, 12),
    Craft('carpentry', 'fittings', (('wood', 3), ('resin', 1)), ('highland', 'forest'), 4, 17),
)


def install_input_history(db):
    """Install input history.

    Parameters: db.
    """
    crafts = {craft.name: craft for craft in CRAFTS}
    rows = db.execute('''SELECT
        o.shop,
        o.year,
        o.product,
        o.units,
        w.settlement,
        w.craft
    FROM workshop_orders o JOIN artisan_shops w ON w.id=o.shop
        WHERE NOT EXISTS(SELECT 1 FROM workshop_order_inputs i WHERE i.shop=o.shop AND i.year=o.year)
        ORDER BY o.year,o.shop''').fetchall()
    for shop, year, product, units, site, name in rows:
        craft = crafts.get(name)
        if craft is None or craft.product != product or units % craft.yield_units:
            continue
        batches = units // craft.yield_units
        db.executemany('''INSERT OR IGNORE INTO workshop_order_inputs
            (shop,year,line,material,units,source_settlement,certainty)
            VALUES(?,?,?,?,?,?,'reconstructed')''',
                       ((shop, year, line, material, batches * quantity, site)
                        for line, (material, quantity) in enumerate(craft.ingredients, 1)))


def install_operator_history(db):
    """Install operator history.

    Parameters: db.
    """
    columns = {row[1] for row in db.execute('PRAGMA table_info(workshop_orders)')}
    if 'operator' not in columns:
        db.execute('ALTER TABLE workshop_orders ADD COLUMN operator INTEGER REFERENCES people(id)')
    if 'operator_certainty' not in columns:
        db.execute("""ALTER TABLE workshop_orders ADD COLUMN operator_certainty TEXT NOT NULL DEFAULT 'unknown'
            CHECK(operator_certainty IN ('recorded','reconstructed','unknown'))""")
    db.execute('''CREATE INDEX IF NOT EXISTS workshop_orders_operator
        ON workshop_orders(operator,year DESC) WHERE operator IS NOT NULL''')
    changes = {}
    events = db.execute('''SELECT
        year,
        kind,
        person,
        detail
    FROM events
        WHERE person IS NOT NULL AND kind IN ('workshop_opened','workshop_succession',
            'workshop_custody_transferred','workshop_custody_returned')
        ORDER BY year,id''').fetchall()
    for year, kind, person, detail in events:
        marker = 'for workshop #' if kind.startswith('workshop_custody_') else 'workshop #'
        offset = detail.find(marker)
        if offset < 0:
            continue
        token = detail[offset + len(marker):].split(None, 1)[0].rstrip('):,')
        if not token.isdigit():
            continue
        changes.setdefault(int(token), []).append((year, person))
    orders = db.execute('''SELECT
        shop,
        year
    FROM workshop_orders
        WHERE operator IS NULL AND operator_certainty='unknown' ORDER BY year,shop''').fetchall()
    for shop, year in orders:
        owner = None
        for change_year, person in changes.get(shop, ()):
            if change_year > year:
                break
            owner = person
        if owner is not None:
            db.execute('''UPDATE workshop_orders SET operator=?,operator_certainty='reconstructed'
                WHERE shop=? AND year=? AND operator IS NULL''', (owner, shop, year))


RAW = {
    'forest': {'wood': 8, 'fiber': 2, 'clay': 2},
    'river valley': {'wood': 3, 'fiber': 5, 'clay': 8},
    'grassland': {'wood': 2, 'fiber': 8, 'clay': 3},
    'wetland': {'wood': 2, 'fiber': 9, 'clay': 7},
    'highland': {'wood': 5, 'fiber': 2, 'clay': 4},
}
PRODUCTS = ('wood', 'fiber', 'clay', *(craft.product for craft in CRAFTS))


def register(db):
    """Register.

    Parameters: db.
    """
    db.executemany('''INSERT OR IGNORE INTO craft_stock(settlement,product,units)
          SELECT id,?,0 FROM settlements''', ((product,) for product in PRODUCTS))


def adjust(db, sid, product, quantity):
    """Adjust.

    Parameters: db, sid, product, quantity.
    """
    return db.execute('''UPDATE craft_stock SET units=units+? WHERE settlement=? AND product=?
        AND units+?>=0''', (quantity, sid, product, quantity)).rowcount == 1


def gather(db, year):
    """Gather.

    Parameters: db, year.
    """
    reports = {}
    for sid, terrain, population, shortage, farmers in db.execute('''SELECT
        s.id,
        s.terrain,
        s.population,
        s.shortage,
        h.workers
    FROM settlements s JOIN harvest_inputs h ON h.settlement=s.id ORDER BY s.id'''):
        for product, weight in RAW[terrain].items():
            amount = max(0, (farmers // 22 + population // 85) * weight // 4)
            if shortage:
                amount = amount * 3 // 5
            stock = db.execute(
                'SELECT units FROM craft_stock WHERE settlement=? AND product=?', (sid, product)).fetchone()[0]
            amount = min(amount, max(0, max(30, population // 3) - stock))
            adjust(db, sid, product, amount)
            reports[(sid, product)] = amount
    return reports


def choose_owner(db, home, year):
    """Choose owner.

    Parameters: db, home, year.
    """
    return db.execute('''SELECT
        p.id,
        p.comprehension,
        f.qualified
    FROM people p JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 23 AND 70 AND f.profession='artisan'
        AND NOT EXISTS (SELECT 1 FROM artisan_shops a WHERE a.owner=p.id AND a.closed IS NULL)
        AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 1''', (home, year)).fetchone()


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    workshop_succession.settle(db, year)
    inactive = db.execute('''SELECT
        w.id,
        w.settlement,
        w.owner,
        w.craft
    FROM artisan_shops w
        JOIN people p ON p.id=w.owner WHERE w.closed IS NULL AND (p.death IS NOT NULL OR p.home<>w.settlement)
        AND NOT EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=w.id AND c.ended IS NULL)
        ORDER BY w.id''').fetchall()
    for sid, home, old, kind in inactive:
        successor = choose_owner(db, home, year)
        if successor:
            db.execute('UPDATE artisan_shops SET owner=?,capacity=? WHERE id=?',
                       (successor[0], max(1, successor[1] // 25 + successor[2]), sid))
            record(db, year, 'workshop_succession',
                   successor[0], f'Inherited workshop #{sid} ({kind})')
        elif not workshop_succession.petition(db, year, sid, home, old):
            db.execute('UPDATE artisan_shops SET closed=? WHERE id=?', (year, sid))
            record(db, year, 'workshop_closed', old, f'Workshop #{sid} ({kind}) closed')


def open_shops(db, year):
    """Open shops.

    Parameters: db, year.
    """
    sites = db.execute('''SELECT
        s.id,
        s.terrain,
        s.population,
        e.treasury,
        c.policy
    FROM settlements s
        JOIN settlement_economy e ON e.settlement=s.id JOIN councils c ON c.settlement=s.id
        WHERE s.population>=60 AND s.shortage=0 AND (s.id+?)%3=0 ORDER BY s.id''', (year,)).fetchall()
    for home, terrain, pop, treasury, policy in sites:
        known = {craft for (craft,) in db.execute('SELECT craft FROM artisan_shops WHERE settlement=? AND closed IS NULL',
                                                  (home,))}
        available = [craft for craft in CRAFTS if craft.name not in known and
                     (terrain in craft.suitable or policy == 'workshops')]
        if not available:
            continue
        craft = min(available, key=lambda item: (item.name == 'carpentry' and 'preserving shed' not in known,
                                                 item.capital, item.name))
        funds = craft.capital + pop // 180
        if treasury < funds:
            continue
        owner = choose_owner(db, home, year)
        if not owner:
            continue
        pid, skill, qualified = owner
        db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (funds, home))
        identity = db.execute('''INSERT INTO artisan_shops(settlement,owner,craft,founded,capacity)
            VALUES(?,?,?,?,?)''', (home, pid, craft.name, year, max(1, skill // 25 + qualified))).lastrowid
        record(db, year, 'workshop_opened', pid,
               f'Opened a {craft.name} as workshop #{identity} in settlement #{home}')


def produce(db, year):
    """Produce.

    Parameters: db, year.
    """
    labor_capacity.capture(db, year)
    crafts = {craft.name: craft for craft in CRAFTS}
    production = {}
    shops = db.execute('''SELECT
        w.id,
        w.settlement,
        w.craft,
        w.capacity,
        s.population,
        c.policy,
        w.owner
    FROM artisan_shops w JOIN settlements s ON s.id=w.settlement JOIN councils c ON c.settlement=s.id
        WHERE w.closed IS NULL AND s.shortage=0 AND w.founded<?
            AND NOT EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=w.id AND c.ended IS NULL)
            AND NOT EXISTS (SELECT 1 FROM people p WHERE p.id=w.owner AND p.death IS NOT NULL)
            AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=w.owner)
            AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=w.owner AND i.resolved IS NULL)
            AND NOT EXISTS (SELECT 1 FROM secluded_studies d WHERE d.person=w.owner AND d.ended IS NULL)
        ORDER BY w.settlement,w.id''', (year,)).fetchall()
    reserve = {}
    for wid, home, kind, capacity, pop, policy, owner in shops:
        craft = crafts[kind]
        if home not in reserve:
            reserve[home] = dict(db.execute(
                'SELECT product,units FROM craft_stock WHERE settlement=?', (home,)))
        stock = reserve[home]
        available = labor_capacity.working_days(db, year, owner)
        annual_capacity = labor_capacity.whole_capacity(db, year, 'workshop', wid, 'batches',
                                                        (capacity + int(policy == 'workshops')) * available)
        batches = min(annual_capacity,
                      *(stock[material] // units for material, units in craft.ingredients))
        room = max(20, pop // 4) - stock[craft.product]
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='commission_market_pressure'"
        ).fetchone():
            deficit = db.execute(
                'SELECT coalesce(sum(deficit),0) FROM commission_market_pressure WHERE settlement=? AND product=? AND year=?',
                (home, craft.product, year),
            ).fetchone()[0]
            if deficit:
                room += deficit
        batches = min(batches, max(0, room // craft.yield_units))
        if batches <= 0:
            continue
        for material, units in craft.ingredients:
            usage = batches * units
            if not adjust(db, home, material, -usage):
                raise ValueError(f'Insufficient reserved {material} for workshop #{wid}.')
            stock[material] -= usage
        units = batches * craft.yield_units
        adjust(db, home, craft.product, units)
        stock[craft.product] += units
        db.execute('''INSERT INTO workshop_orders
            (shop,year,product,units,operator,operator_certainty) VALUES(?,?,?,?,?,'recorded')''',
                   (wid, year, craft.product, units, owner))
        db.executemany('''INSERT INTO workshop_order_inputs
            (shop,year,line,material,units,source_settlement,certainty)
            VALUES(?,?,?,?,?,?,'recorded')''',
                       ((wid, year, line, material, batches * quantity, home)
                        for line, (material, quantity) in enumerate(craft.ingredients, 1)))
        expertise.credit(db, owner, 'artisan', year,
                         f'workshop #{wid} production', min(10, 2 + batches))
        production[(home, craft.product)] = production.get((home, craft.product), 0) + units
    return production


def finish(db, year, gathered, produced):
    """Finish.

    Parameters: db, year, gathered, produced.
    """
    db.executemany('INSERT INTO craft_years VALUES(?,?,?,?,?,?)',
                   ((home, product, year, gathered.get((home, product), 0), produced.get((home, product), 0), stock)
                    for home, product, stock in db.execute('SELECT settlement,product,units FROM craft_stock ORDER BY settlement,product')))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    register(db)
    maintain(db, year)
    gathered = gather(db, year)
    produced = produce(db, year)
    open_shops(db, year)
    finish(db, year, gathered, produced)


def snapshot_balances(db, year):
    """Snapshot balances.

    Parameters: db, year.
    """
    db.execute('''UPDATE craft_years SET stock=s.units FROM craft_stock s WHERE craft_years.year=?
        AND craft_years.settlement=s.settlement AND craft_years.product=s.product''', (year,))


def inspect(db, sid, page=1):
    """Inspect.

    Parameters: db, sid, page.
    """
    if page < 1 or page > 1000000:
        raise ValueError('Invalid page')
    for product, stock in db.execute('SELECT product,units FROM craft_stock WHERE settlement=? ORDER BY product', (sid,)):
        print(f'{product} | {stock:,} stored')
    shops = db.execute('''SELECT
        id,
        craft,
        owner,
        founded,
        capacity,
        closed
    FROM artisan_shops WHERE settlement=? ORDER BY founded DESC,id DESC LIMIT 26 OFFSET ?''', (sid, (page - 1) * 25)).fetchall()
    for wid, name, pid, year, capacity, closed in shops[:25]:
        print(f'Workshop #{wid} {name} | artisan #{pid} | founded {year} | capacity {capacity}' +
              (f' | closed year {closed}' if closed is not None else ''))
        for order_year, product, units, operator, certainty in db.execute('''SELECT
            year,
            product,
            units,
            operator,
            operator_certainty
        FROM workshop_orders
            WHERE shop=? ORDER BY year DESC LIMIT 8''', (wid,)):
            maker = f' by artisan #{operator}' if operator is not None else ''
            print(f'  Year {order_year}: {units} {product}{maker} ({certainty} operator record)')
            for material, amount, source, certainty in db.execute('''SELECT
                material,
                units,
                source_settlement,
                certainty
            FROM workshop_order_inputs WHERE shop=? AND year=? ORDER BY line''', (wid, order_year)):
                print(f'    Input: {material} x{amount} from settlement #{source} ({certainty})')
    if len(shops) > 25:
        print(f'More workshops on page {page+1}.')


def inspect_operator(db, person):
    """Inspect operator.

    Parameters: db, person.
    """
    for shop, year, product, units, certainty in db.execute('''SELECT
        shop,
        year,
        product,
        units,
        operator_certainty
    FROM workshop_orders WHERE operator=? ORDER BY year DESC,shop DESC LIMIT 10''', (person,)):
        print(
            f'Workshop #{shop} | year {year} | produced {units} {product} ({certainty} operator record)')
