"""Expand busy workshops using guild capital, tools and manufactured fittings."""

from mandate_sim.economy import guild_tools, workshops
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE workshop_upgrades(
    id INTEGER PRIMARY KEY, shop INTEGER NOT NULL REFERENCES artisan_shops(id),
    guild INTEGER NOT NULL REFERENCES guilds(id), approved INTEGER NOT NULL, due INTEGER NOT NULL,
    baseline INTEGER NOT NULL CHECK(baseline>0), intended INTEGER NOT NULL CHECK(intended>0),
    shortage_years INTEGER NOT NULL CHECK(shortage_years>=2),
    funds INTEGER NOT NULL CHECK(funds>0), tools INTEGER NOT NULL CHECK(tools>0),
    fittings INTEGER NOT NULL CHECK(fittings>0), ended INTEGER,
    outcome TEXT CHECK(outcome IN ('completed','cancelled','expired')),
    gained INTEGER NOT NULL DEFAULT 0 CHECK(gained BETWEEN 0 AND intended),
    CHECK(due>approved), CHECK((ended IS NULL)=(outcome IS NULL)),
    CHECK((outcome IS 'completed')=(gained>0))
);
CREATE UNIQUE INDEX active_workshop_upgrade ON workshop_upgrades(shop) WHERE ended IS NULL;
CREATE UNIQUE INDEX active_guild_upgrade ON workshop_upgrades(guild) WHERE ended IS NULL;
"""


PRODUCTS = {craft.name: craft.product for craft in workshops.CRAFTS}
CAPACITY_LIMIT = 12


def demand_history(db, town, shop, product, year):
    """Demand history.

    Parameters: db, town, shop, product, year.
    """
    return db.execute('''SELECT count(*) FROM goods_prices p
        JOIN workshop_orders w ON w.shop=? AND w.year=p.year
        WHERE p.settlement=? AND p.product=? AND p.year BETWEEN ?-4 AND ?
          AND p.desired-p.available>=4''', (shop, town, product, year, year)).fetchone()[0]


def propose(db, year):
    """Propose.

    Parameters: db, year.
    """
    sites = db.execute('''SELECT
        a.id,
        a.settlement,
        a.craft,
        a.capacity,
        a.owner,
        g.id
    FROM artisan_shops a
        JOIN guild_members m ON m.person=a.owner AND m.left IS NULL
        JOIN guilds g ON g.id=m.guild AND g.settlement=a.settlement
        JOIN settlements s ON s.id=a.settlement
        WHERE a.closed IS NULL AND a.founded<=?-2 AND a.capacity<? AND s.shortage=0
          AND g.profession='artisan' AND g.closed IS NULL AND g.treasury>=20
          AND NOT EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=a.id AND c.ended IS NULL)
          AND NOT EXISTS (SELECT 1 FROM workshop_upgrades u WHERE u.shop=a.id AND
              (u.ended IS NULL OR u.ended>=?-4))
          AND NOT EXISTS (SELECT 1 FROM workshop_upgrades u WHERE u.guild=g.id AND u.ended IS NULL)
        ORDER BY g.id,a.capacity,a.id''', (year, CAPACITY_LIMIT, year)).fetchall()
    sponsored = set()
    for shop, town, craft, capacity, owner, guild in sites:
        if guild in sponsored:
            continue
        years = demand_history(db, town, shop, PRODUCTS[craft], year)
        if years < 2:
            continue
        size = min(CAPACITY_LIMIT - capacity, 2 if years >= 4 else 1)
        cash, tools, fittings = 8 + size * 4, 2 * size, 3 * size
        identity = db.execute('''INSERT INTO workshop_upgrades(shop,guild,approved,due,baseline,
            intended,shortage_years,funds,tools,fittings) VALUES(?,?,?,?,?,?,?,?,?,?)''',
                              (shop, guild, year, year + 1, capacity, size, years, cash, tools, fittings)).lastrowid
        sponsored.add(guild)
        record(db, year, 'workshop_upgrade_approved', owner,
               f'Guild #{guild} approved upgrade #{identity} for workshop #{shop} after {years} years of unmet demand')


def pay(db, year, guild, town, funds, tools, fittings):
    """Pay.

    Parameters: db, year, guild, town, funds, tools, fittings.
    """
    balance = db.execute('SELECT treasury FROM guilds WHERE id=?', (guild,)).fetchone()
    equipment = db.execute(
        'SELECT tools FROM settlement_economy WHERE settlement=?', (town,)).fetchone()
    municipal = max(0, equipment[0] - 2) if equipment is not None else 0
    reserve = max(0, tools - municipal)
    if balance[0] < funds + 5 or equipment is None or reserve > guild_tools.available(db, guild):
        return False
    if not workshops.adjust(db, town, 'fittings', -fittings):
        return False
    db.execute('UPDATE guilds SET treasury=treasury-? WHERE id=?', (funds, guild))
    guild_tools.draw(db, year, guild, reserve)
    db.execute('UPDATE settlement_economy SET tools=tools-? WHERE settlement=?',
               (tools - reserve, town))
    return True


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    queue = db.execute('''SELECT u.id,u.shop,u.guild,u.due,u.intended,u.funds,u.tools,u.fittings,
        a.owner,a.settlement,a.capacity,a.closed,g.closed,s.shortage,
        EXISTS (SELECT 1 FROM guild_members m WHERE m.guild=u.guild AND m.person=a.owner AND m.left IS NULL),
        EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=a.id AND c.ended IS NULL)
        FROM workshop_upgrades u JOIN artisan_shops a ON a.id=u.shop JOIN guilds g ON g.id=u.guild
        JOIN settlements s ON s.id=a.settlement WHERE u.ended IS NULL AND u.due<=? ORDER BY u.due,u.id''',
                       (year,)).fetchall()
    for identity, shop, guild, due, intended, funds, tools, fittings, owner, town, capacity, closed, guild_closed, shortage, member, held in queue:
        gained = 0
        if closed is not None or guild_closed is not None or capacity + intended > CAPACITY_LIMIT:
            outcome = 'cancelled'
        elif not held and not member:
            outcome = 'cancelled'
        elif year > due + 2:
            outcome = 'expired'
        elif not (held or shortage) and pay(db, year, guild, town, funds, tools, fittings):
            outcome = 'completed'
            gained = intended
            db.execute('UPDATE artisan_shops SET capacity=capacity+? WHERE id=?', (gained, shop))
        else:
            continue
        db.execute('UPDATE workshop_upgrades SET ended=?,outcome=?,gained=? WHERE id=?',
                   (year, outcome, gained, identity))
        record(db, year, 'workshop_upgrade_' + outcome, owner,
               f'Upgrade #{identity} for workshop #{shop} {outcome}, capacity increased by {gained}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    settle(db, year)
    propose(db, year)


def inspect(db, shop):
    """Inspect.

    Parameters: db, shop.
    """
    for identity, guild, approved, due, baseline, intended, years, funds, tools, fittings, outcome, gained in db.execute('''SELECT
        id,
        guild,
        approved,
        due,
        baseline,
        intended,
        shortage_years,
        funds,
        tools,
        fittings,
        outcome,
        gained
    FROM workshop_upgrades WHERE shop=? ORDER BY approved DESC,id DESC LIMIT 20''', (shop,)):
        state = f'{outcome}, +{gained} capacity' if outcome is not None else f'due {due}'
        print(f'Upgrade #{identity} | year {approved} | guild #{guild} | capacity {baseline} to {baseline+intended}'
              f' | {years} years of unmet demand | {funds} funds, {tools} tools, {fittings} fittings | {state}')
