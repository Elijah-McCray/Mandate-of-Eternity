"""Civic construction purchases from independently owned household joineries."""

from mandate_sim.economy import household_trades
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get

SCHEMA = """
CREATE TABLE household_civic_orders(
    project INTEGER PRIMARY KEY REFERENCES civic_projects(id), trade INTEGER NOT NULL REFERENCES household_trades(id),
    opened INTEGER NOT NULL, due INTEGER NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
    price INTEGER NOT NULL CHECK(price>0), escrow INTEGER NOT NULL CHECK(escrow>=0),
    closed INTEGER, result TEXT CHECK(result IN ('delivered','cancelled','expired')),
    CHECK((closed IS NULL)=(result IS NULL))
);
CREATE TABLE civic_fitting_installations(
    project INTEGER PRIMARY KEY REFERENCES household_civic_orders(project), year INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity>0), paid INTEGER NOT NULL CHECK(paid>0)
);
"""


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    rows = db.execute("""SELECT q.project,q.trade,q.quantity,q.price,q.escrow,q.due,p.state,p.settlement,
        t.closed,t.household,t.settlement,coalesce(s.amount,0)
        FROM household_civic_orders q JOIN civic_projects p ON p.id=q.project
        JOIN household_trades t ON t.id=q.trade LEFT JOIN household_trade_stock s
          ON s.trade=t.id AND s.product='fittings'
        WHERE q.closed IS NULL AND q.opened<? ORDER BY q.opened,q.project""", (year,)).fetchall()
    for project, trade, quantity, price, escrow, due, state, town, closed, household, location, stock in rows:
        if state != 'building' or closed is not None or location != town:
            result = 'cancelled'
        elif year > due:
            result = 'expired'
        elif stock >= quantity:
            household_trades.shop_stock(db, trade, 'fittings', -quantity)
            db.execute('UPDATE households SET savings=savings+? WHERE id=?', (escrow, household))
            db.execute('INSERT INTO civic_fitting_installations VALUES(?,?,?,?)',
                       (project, year, quantity, escrow))
            db.execute('UPDATE construction_sites SET progress=min(100,progress+?) WHERE project=?',
                       (min(8, quantity), project))
            db.execute('UPDATE civic_projects SET due=max(?+1,due-1) WHERE id=?', (year, project))
            record(db, year, 'household_fittings_installed', None,
                   f'Household trade #{trade} supplied {quantity} fittings to civic project #{project}')
            result = 'delivered'
        else:
            continue
        if result != 'delivered':
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (escrow, town))
        db.execute('UPDATE household_civic_orders SET escrow=0,closed=?,result=? WHERE project=?',
                   (year, result, project))


def request(db, year):
    """Request.

    Parameters: db, year.
    """
    if not get(db, 'household-civic-supply'):
        return
    rows = db.execute("""SELECT p.id,p.settlement,t.id,coalesce(s.amount,0),t.level
        FROM civic_projects p JOIN household_trades t ON t.settlement=p.settlement AND t.closed IS NULL
        JOIN people w ON w.id=t.proprietor LEFT JOIN household_trade_stock s
          ON s.trade=t.id AND s.product='fittings'
        WHERE p.state='building' AND p.due>=?+2 AND t.craft='joinery' AND w.death IS NULL
          AND NOT EXISTS(SELECT 1 FROM household_civic_orders q WHERE q.project=p.id)
          AND NOT EXISTS(SELECT 1 FROM civic_fitting_orders q WHERE q.project=p.id AND q.settled IS NULL)
        ORDER BY p.id,coalesce(s.amount,0) DESC,t.level DESC,t.id""", (year,)).fetchall()
    for project, town, trade, stock, level in rows:
        if db.execute('SELECT 1 FROM household_civic_orders WHERE project=?', (project,)).fetchone():
            continue
        if stock < 2:
            continue
        quantity = min(6, stock)
        price = max(2, 5 - level // 2)
        cost = quantity * price
        if not db.execute("""UPDATE settlement_economy SET treasury=treasury-?
            WHERE settlement=? AND treasury>=?""", (cost, town, cost + 12)).rowcount:
            continue
        db.execute('INSERT INTO household_civic_orders VALUES(?,?,?,?,?,?,?,NULL,NULL)',
                   (project, trade, year, year + 2, quantity, price, cost))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    settle(db, year)
    request(db, year)


def inspect(db, project):
    """Inspect.

    Parameters: db, project.
    """
    row = db.execute("""SELECT
        trade,
        opened,
        due,
        quantity,
        price,
        escrow,
        closed,
        result
    FROM household_civic_orders WHERE project=?""", (project,)).fetchone()
    if row:
        print(f'Trade #{row[0]} | ordered {row[1]} due {row[2]} | {row[3]} fittings at {row[4]}'
              f' | escrow {row[5]} | {row[7] or "open"}')
    else:
        print('No household supply order recorded.')
