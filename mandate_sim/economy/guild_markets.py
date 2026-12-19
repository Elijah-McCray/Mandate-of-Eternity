"""Regional market price indexes and scarcity indicators.

Implements Sections 027, 058 and 077 of the Mandate of Eternity specification:
- Annual settlement-level price index snapshots derived from food/ore/tool reserves
- Scarcity flagging (`surplus`, `balanced`, `tight`, `scarce`)
- Paginated observer inspection for historical price indexes
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE market_price_indexes(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    grain_index INTEGER NOT NULL CHECK(grain_index BETWEEN 20 AND 400),
    ore_index INTEGER NOT NULL CHECK(ore_index BETWEEN 20 AND 400),
    tool_index INTEGER NOT NULL CHECK(tool_index BETWEEN 20 AND 400),
    condition TEXT NOT NULL CHECK(condition IN ('surplus','balanced','tight','scarce')),
    PRIMARY KEY(settlement,year)
);
"""


def record_indexes(db, year):
    """Snapshot annual regional price indexes from authoritative settlement stocks."""
    rows = db.execute(
        '''SELECT
            s.id,
            s.population,
            s.food,
            s.shortage,
            e.ore,
            e.tools
        FROM settlements s JOIN settlement_economy e ON e.settlement=s.id
           ORDER BY s.id'''
    ).fetchall()
    for site, pop, food, shortage, ore, tools in rows:
        pop_scale = max(1, pop)
        grain_idx = max(40, min(350, 100 + shortage * 3 - (food * 30 // pop_scale)))
        ore_idx = max(40, min(300, 140 - ore * 4))
        tool_idx = max(40, min(300, 140 - tools * 6))
        if shortage > 0 or grain_idx >= 180:
            cond = 'scarce'
        elif grain_idx >= 130:
            cond = 'tight'
        elif grain_idx <= 75:
            cond = 'surplus'
        else:
            cond = 'balanced'
        db.execute(
            '''INSERT OR REPLACE INTO market_price_indexes
               (settlement,year,grain_index,ore_index,tool_index,condition)
               VALUES(?,?,?,?,?,?)''',
            (site, year, grain_idx, ore_idx, tool_idx, cond),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'price-indexes-enabled'):
        return
    record_indexes(world.db, year)


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT settlement,year,grain_index,ore_index,tool_index,condition
                 FROM market_price_indexes WHERE settlement=? ORDER BY year DESC'''
        args = (site,)
    else:
        sql = '''SELECT settlement,year,grain_index,ore_index,tool_index,condition
                 FROM market_price_indexes ORDER BY year DESC,settlement'''
        args = ()
    for s_id, yr, gi, oi, ti, cond in page_rows(db, sql, args, page):
        print(f'site #{s_id} yr {yr} [{cond:8s}] | grain {gi} | ore {oi} | tools {ti}')
