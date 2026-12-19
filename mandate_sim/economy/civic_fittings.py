"""Town construction can buy fittings from local guild workshops to finish sooner."""

from mandate_sim.economy.workshops import adjust
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE civic_fitting_orders(
    project INTEGER PRIMARY KEY REFERENCES civic_projects(id),
    workshop INTEGER NOT NULL REFERENCES artisan_shops(id),
    guild INTEGER NOT NULL REFERENCES guilds(id),
    requested INTEGER NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
    unit_price INTEGER NOT NULL CHECK(unit_price>0), settled INTEGER,
    outcome TEXT CHECK(outcome IN ('delivered','cancelled','expired')),
    CHECK((settled IS NULL)=(outcome IS NULL))
);
CREATE INDEX pending_civic_fittings ON civic_fitting_orders(requested,project) WHERE settled IS NULL;
"""


def request(db, year):
    """Request.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT p.id,w.id,g.id,p.tools,coalesce(v.price,6)
        FROM civic_projects p JOIN artisan_shops w ON w.settlement=p.settlement
        JOIN guild_members m ON m.person=w.owner AND m.left IS NULL
        JOIN guilds g ON g.id=m.guild AND g.settlement=p.settlement
        JOIN settlements s ON s.id=p.settlement
        LEFT JOIN goods_prices v ON v.settlement=p.settlement AND v.product='fittings' AND v.year=?
        WHERE p.state='building' AND p.due>=?+2 AND s.shortage=0
          AND w.craft='carpentry' AND w.closed IS NULL AND g.closed IS NULL AND g.profession='artisan'
          AND NOT EXISTS (SELECT 1 FROM civic_fitting_orders q WHERE q.project=p.id)
          AND NOT EXISTS (SELECT 1 FROM household_civic_orders q WHERE q.project=p.id
              AND (q.closed IS NULL OR q.result='delivered'))
          AND EXISTS (SELECT 1 FROM workshop_orders o WHERE o.shop=w.id
              AND o.product='fittings' AND o.year BETWEEN ?-2 AND ?)
        ORDER BY p.id''', (year, year, year, year)).fetchall()
    for project, shop, guild, tools, price in candidates:
        quantity = max(2, min(6, tools // 5))
        db.execute('INSERT INTO civic_fitting_orders VALUES(?,?,?,?,?,?,NULL,NULL)',
                   (project, shop, guild, year, quantity, min(9, price)))
        record(db, year, 'civic_fittings_requested', None,
               f'Civic project #{project} requested {quantity} fittings from workshop #{shop}')


def deliver(db, town, guild, quantity, price):
    """Deliver.

    Parameters: db, town, guild, quantity, price.
    """
    cost = quantity * price
    cash = db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?',
                      (town,)).fetchone()
    if not cash or cash[0] < cost + 12 or not adjust(db, town, 'fittings', -quantity):
        return False
    db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (cost, town))
    db.execute('UPDATE guilds SET treasury=treasury+? WHERE id=?', (cost, guild))
    return True


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    orders = db.execute('''SELECT q.project,q.workshop,q.guild,q.quantity,q.unit_price,
        p.settlement,p.due,p.state,w.closed,g.closed,s.shortage,
        EXISTS (SELECT 1 FROM guild_members m WHERE m.person=w.owner AND m.guild=g.id AND m.left IS NULL),
        EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=w.id AND c.ended IS NULL)
        FROM civic_fitting_orders q JOIN civic_projects p ON p.id=q.project
        JOIN artisan_shops w ON w.id=q.workshop JOIN guilds g ON g.id=q.guild
        JOIN settlements s ON s.id=p.settlement
        WHERE q.settled IS NULL AND q.requested<? ORDER BY q.requested,q.project''', (year,)).fetchall()
    for project, shop, guild, quantity, price, town, due, state, shop_closed, guild_closed, shortage, member, held in orders:
        if state != 'building' or shop_closed is not None or guild_closed is not None or (not member and not held):
            outcome = 'cancelled'
        elif due <= year:
            outcome = 'expired'
        elif not (shortage or held) and deliver(db, town, guild, quantity, price):
            outcome = 'delivered'
            db.execute('UPDATE civic_projects SET due=due-1 WHERE id=?', (project,))
            record(db, year, 'civic_fittings_delivered', None,
                   f'Workshop #{shop} supplied fittings to project #{project}, advancing completion by one year')
        else:
            continue
        db.execute('UPDATE civic_fitting_orders SET settled=?,outcome=? WHERE project=?',
                   (year, outcome, project))


def inspect(db, town):
    """Inspect.

    Parameters: db, town.
    """
    for project, shop, year, quantity, price, outcome in db.execute('''SELECT
        q.project,
        q.workshop,
        q.requested,
        q.quantity,
        q.unit_price,
        q.outcome
    FROM civic_fitting_orders q JOIN civic_projects p ON p.id=q.project
        WHERE p.settlement=? ORDER BY q.requested DESC,q.project DESC LIMIT 20''', (town,)):
        print(f'Project #{project} | workshop #{shop} | ordered {year} | {quantity} fittings at {price} each'
              f' | {outcome or "pending"}')
