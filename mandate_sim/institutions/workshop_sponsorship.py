"""Artisan guilds sponsor workshops that fill gaps in local production."""

from mandate_sim.economy.workshops import CRAFTS, adjust
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE guild_workshop_projects(
    id INTEGER PRIMARY KEY, guild INTEGER NOT NULL REFERENCES guilds(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), artisan INTEGER NOT NULL REFERENCES people(id),
    craft TEXT NOT NULL, opened INTEGER NOT NULL, due INTEGER NOT NULL,
    funds INTEGER NOT NULL CHECK(funds>0), lumber INTEGER NOT NULL CHECK(lumber>0),
    demand_gap INTEGER NOT NULL CHECK(demand_gap>0), ended INTEGER,
    outcome TEXT CHECK(outcome IN ('opened','cancelled','expired')),
    shop INTEGER UNIQUE REFERENCES artisan_shops(id),
    CHECK((ended IS NULL)=(outcome IS NULL)), CHECK((outcome IS 'opened')=(shop IS NOT NULL))
);
CREATE UNIQUE INDEX active_guild_workshop ON guild_workshop_projects(guild) WHERE ended IS NULL;
CREATE UNIQUE INDEX active_sponsored_artisan ON guild_workshop_projects(artisan) WHERE ended IS NULL;
CREATE INDEX scheduled_guild_workshops ON guild_workshop_projects(due,id) WHERE ended IS NULL;
"""


def available_artisan(db, guild, town, year):
    """Available artisan.

    Parameters: db, guild, town, year.
    """
    return db.execute('''SELECT m.person FROM guild_members m JOIN people p ON p.id=m.person
        JOIN professions f ON f.person=p.id
        WHERE m.guild=? AND m.left IS NULL AND p.home=? AND p.death IS NULL AND f.profession='artisan'
          AND f.qualified AND m.standing>=55
          AND NOT EXISTS (SELECT 1 FROM artisan_shops s WHERE s.owner=p.id AND s.closed IS NULL)
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM guild_workshop_projects q WHERE q.artisan=p.id AND q.ended IS NULL)
        ORDER BY EXISTS (SELECT 1 FROM guild_credential_reviews c WHERE c.person=p.id AND c.destination=m.guild
            AND c.outcome='recognized' AND c.settled>=?-4) DESC,m.standing DESC,p.id LIMIT 1''',
                      (guild, town, year)).fetchone()


def choose_craft(db, town, year, terrain, policy):
    """Choose craft.

    Parameters: db, town, year, terrain, policy.
    """
    markets = {product: gap for product, gap in db.execute('''SELECT product,desired-available
        FROM goods_prices WHERE settlement=? AND year=? AND desired>available''', (town, year))}
    shops = {kind for (kind,) in db.execute(
        'SELECT craft FROM artisan_shops WHERE settlement=? AND closed IS NULL', (town,))}
    inventory = dict(db.execute(
        'SELECT product,units FROM craft_stock WHERE settlement=?', (town,)))
    options = [craft for craft in CRAFTS if markets.get(craft.product, 0) >= 4 and craft.name not in shops and
               (terrain in craft.suitable or policy == 'workshops') and
               all(inventory.get(product, 0) >= units for product, units in craft.ingredients)]
    chosen = max(options, key=lambda craft: (
        markets[craft.product], -craft.capital, craft.name), default=None)
    return (chosen, markets[chosen.product]) if chosen else None


def commission(db, year):
    """Commission.

    Parameters: db, year.
    """
    sponsors = db.execute('''SELECT
        g.id,
        s.id,
        s.terrain,
        c.policy
    FROM guilds g JOIN settlements s ON s.id=g.settlement
        JOIN councils c ON c.settlement=s.id WHERE g.closed IS NULL AND g.profession='artisan'
          AND g.treasury>=21 AND s.shortage=0 AND NOT EXISTS (
              SELECT 1 FROM guild_workshop_projects q WHERE q.guild=g.id
                AND (q.ended IS NULL OR q.ended>=?-3))
        ORDER BY g.id''', (year,)).fetchall()
    for guild, town, terrain, policy in sponsors:
        plan = choose_craft(db, town, year, terrain, policy)
        artisan = available_artisan(db, guild, town, year) if plan is not None else None
        if artisan is None:
            continue
        craft, gap = plan
        cash = craft.capital + 4
        if not db.execute('UPDATE guilds SET treasury=treasury-? WHERE id=? AND treasury>=?',
                          (cash, guild, cash + 5)).rowcount:
            continue
        identity = db.execute('''INSERT INTO guild_workshop_projects(guild,settlement,artisan,craft,opened,due,
            funds,lumber,demand_gap) VALUES(?,?,?,?,?,?,?,?,?)''',
                              (guild, town, artisan[0], craft.name, year, year + 1, cash, 4 + craft.capital // 5, gap)).lastrowid
        record(db, year, 'guild_workshop_commissioned',
               artisan[0], f'Guild #{guild} sponsored workshop project #{identity}')


def open_shop(db, year, town, artisan, craft, skill):
    """Open shop.

    Parameters: db, year, town, artisan, craft, skill.
    """
    return db.execute('''INSERT INTO artisan_shops(settlement,owner,craft,founded,capacity)
        VALUES(?,?,?,?,?)''', (town, artisan, craft, year, max(2, 1 + skill // 25))).lastrowid


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    queue = db.execute('''SELECT
        q.id,
        q.guild,
        q.settlement,
        q.artisan,
        q.craft,
        q.due,
        q.funds,
        q.lumber,
        g.closed,
        p.home,
        p.death,
        p.comprehension,
        s.shortage
    FROM guild_workshop_projects q JOIN guilds g ON g.id=q.guild JOIN people p ON p.id=q.artisan
        JOIN settlements s ON s.id=q.settlement WHERE q.ended IS NULL AND q.due<=? ORDER BY q.due,q.id''',
                       (year,)).fetchall()
    for identity, guild, town, artisan, craft, due, cash, lumber, closed, home, death, skill, shortage in queue:
        conflict = db.execute('''SELECT 1 FROM artisan_shops WHERE closed IS NULL
            AND (owner=? OR (settlement=? AND craft=?))''', (artisan, town, craft)).fetchone()
        shop = None
        if closed is not None or death is not None or home != town or conflict:
            outcome = 'cancelled'
        elif year > due + 2:
            outcome = 'expired'
        elif not shortage and adjust(db, town, 'wood', -lumber):
            shop = open_shop(db, year, town, artisan, craft, skill)
            outcome = 'opened'
        else:
            continue
        if shop is None:
            if closed is None:
                db.execute('UPDATE guilds SET treasury=treasury+? WHERE id=?', (cash, guild))
            else:
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (cash, town))
        db.execute('UPDATE guild_workshop_projects SET ended=?,outcome=?,shop=? WHERE id=?',
                   (year, outcome, shop, identity))
        detail = f' as shop #{shop}' if shop is not None else ', funds returned'
        record(db, year, 'guild_workshop_' + outcome, artisan,
               f'Guild workshop project #{identity} {outcome}{detail}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    settle(db, year)
    commission(db, year)


def inspect(db, guild):
    """Inspect.

    Parameters: db, guild.
    """
    for identity, artisan, craft, year, due, funds, lumber, gap, outcome, shop in db.execute('''SELECT
        id,
        artisan,
        craft,
        opened,
        due,
        funds,
        lumber,
        demand_gap,
        outcome,
        shop
    FROM guild_workshop_projects
        WHERE guild=? ORDER BY opened DESC,id DESC LIMIT 20''', (guild,)):
        status = f'opened as shop #{shop}' if shop is not None else outcome or f'due {due}'
        print(f'Project #{identity} | year {year} | {craft} by person #{artisan} | unmet demand {gap}'
              f' | {funds} funds, {lumber} wood | {status}')
