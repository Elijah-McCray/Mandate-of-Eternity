"""Managed fish ponds, aquaculture stocks, and seasonal catch ledgers.

Implements Sections 022, 054, and 095 of the Mandate of Eternity specification:
- Settlement aquaculture ponds raising carp, perch, eel, lotus-fish, or crab
- Stock health, water clarity, restocking upkeep, and annual harvest yields
- Paginated observer inspection for fish ponds
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE fish_ponds(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    dug_year INTEGER NOT NULL,
    stock_kind TEXT NOT NULL CHECK(stock_kind IN ('carp','perch','eel','lotus_fish','river_crab')),
    stock_level INTEGER NOT NULL DEFAULT 72 CHECK(stock_level BETWEEN 0 AND 100),
    water_clarity INTEGER NOT NULL DEFAULT 76 CHECK(water_clarity BETWEEN 0 AND 100),
    catches_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('abundant','steady','low','drained'))
);
"""

STOCKS = ('carp', 'perch', 'eel', 'lotus_fish', 'river_crab')


def step_ponds(db, year, seed):
    """Dig managed fish ponds and track annual harvests and water quality."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=55 AND e.treasury>=18
             AND NOT EXISTS (SELECT 1 FROM fish_ponds f WHERE f.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'fish-pond-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        stock = STOCKS[rng.randrange(len(STOCKS))]
        db.execute(
            '''INSERT OR IGNORE INTO fish_ponds
               (settlement,dug_year,stock_kind,stock_level,water_clarity,status)
               VALUES(?,?,?,72,76,'steady')''',
            (site, year, stock),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            stock_level,
            water_clarity,
            catches_total
        FROM fish_ponds WHERE status<>'drained' ORDER BY id'''
    ).fetchall()
    for pid, site, stock, clarity, catches in rows:
        rng = rng_for(seed, 'fish-pond-step', pid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=12',
                (site,),
            ).rowcount
        )
        new_clarity = max(0, min(100, clarity + (2 if paid else -4)))
        growth = 6 if new_clarity >= 55 else 1
        catch = 3 + rng.randrange(4)
        new_stock = max(0, min(100, stock + growth - catch))
        if new_clarity >= 30 and stock >= 25:
            catches += 1
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+2 WHERE settlement=?',
                (site,),
            )
        if new_stock == 0 or new_clarity == 0:
            status = 'drained'
        elif new_stock < 35:
            status = 'low'
        elif new_stock >= 75:
            status = 'abundant'
        else:
            status = 'steady'
        db.execute(
            '''UPDATE fish_ponds SET stock_level=?,water_clarity=?,catches_total=?,status=?
               WHERE id=?''',
            (new_stock, new_clarity, catches, status, pid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'fish-ponds-enabled'):
        return
    step_ponds(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for pid, site, yr, kind, stock, clarity, catches, status in page_rows(
        db,
        '''SELECT id,settlement,dug_year,stock_kind,stock_level,water_clarity,catches_total,status
           FROM fish_ponds ORDER BY catches_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Pond #{pid} site #{site} {kind} [{status}] | stock {stock}% clarity {clarity}% '
            f'| {catches} catches | dug {yr}'
        )
