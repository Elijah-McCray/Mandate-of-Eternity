"""Winter ice houses, cold-storage cellars, and summer preservation ledgers.

Implements Sections 022, 055, and 100 of the Mandate of Eternity specification:
- Insulated settlement ice houses storing winter-cut ice blocks
- Melt loss tracking, insulation condition, and cold-storage revenue
- Paginated observer inspection for ice houses
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ice_houses(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    built_year INTEGER NOT NULL,
    capacity INTEGER NOT NULL DEFAULT 60 CHECK(capacity>0),
    ice_stock INTEGER NOT NULL DEFAULT 40 CHECK(ice_stock>=0),
    insulation INTEGER NOT NULL DEFAULT 80 CHECK(insulation BETWEEN 0 AND 100),
    seasons_served INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('full','low','thawed','ruined'))
);
"""


def step_houses(db, year, seed):
    """Construct settlement ice houses and run annual freeze/melt cycles."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=85 AND e.treasury>=24
             AND NOT EXISTS (SELECT 1 FROM ice_houses h WHERE h.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'ice-house-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO ice_houses(settlement,built_year,capacity,ice_stock,insulation,status)
               VALUES(?,?,60,40,80,'full')''',
            (site, year),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            capacity,
            ice_stock,
            insulation,
            seasons_served
        FROM ice_houses WHERE status<>'ruined' ORDER BY id'''
    ).fetchall()
    for hid, site, cap, stock, ins, seasons in rows:
        rng = rng_for(seed, 'ice-house-step', hid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        new_ins = max(0, min(100, ins + (2 if paid else -5)))
        harvest = 12 + rng.randrange(14) if paid else 4 + rng.randrange(6)
        melt = max(4, (100 - new_ins) // 4 + rng.randrange(8))
        new_stock = max(0, min(cap, stock + harvest - melt))
        if new_stock >= 20 and new_ins >= 35:
            seasons += 1
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+2 WHERE settlement=?',
                (site,),
            )
        if new_ins == 0:
            status = 'ruined'
        elif new_stock == 0:
            status = 'thawed'
        elif new_stock < cap // 3:
            status = 'low'
        else:
            status = 'full'
        db.execute(
            '''UPDATE ice_houses
               SET ice_stock=?,insulation=?,seasons_served=?,status=?
               WHERE id=?''',
            (new_stock, new_ins, seasons, status, hid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'ice-houses-enabled'):
        return
    step_houses(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for hid, site, yr, cap, stock, ins, seasons, status in page_rows(
        db,
        '''SELECT id,settlement,built_year,capacity,ice_stock,insulation,seasons_served,status
           FROM ice_houses ORDER BY seasons_served DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'IceHouse #{hid} site #{site} [{status}] | {stock}/{cap} blocks '
            f'| insul {ins}% | {seasons} seasons | built {yr}'
        )
