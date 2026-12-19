"""Seasonal shrine fairs uniting pilgrimages, stalls, lanterns, and local commerce.

Implements Sections 035, 062, and 086 of the Mandate of Eternity specification:
- Recurring temple and shrine fairs hosted at settlements with active shrines
- Stall counts, pilgrim attendance, revenue, and lantern-guild synergy
- Paginated observer inspection for shrine fairs
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE shrine_fairs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    season TEXT NOT NULL CHECK(season IN ('spring','summer','autumn','winter')),
    stalls INTEGER NOT NULL CHECK(stalls>0),
    attendance INTEGER NOT NULL CHECK(attendance>0),
    revenue INTEGER NOT NULL DEFAULT 0 CHECK(revenue>=0),
    lantern_lit INTEGER NOT NULL DEFAULT 0 CHECK(lantern_lit IN (0,1))
);
CREATE INDEX shrine_fairs_by_site ON shrine_fairs(settlement,year DESC,id DESC);
"""

SEASONS = ('spring', 'summer', 'autumn', 'winter')


def _has_table(db, name):
    """
     * Has table.
     *
     * Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _has_shrine(db, settlement):
    """
     * Has shrine.
     *
     * Parameters: db, settlement.
    """
    if not _has_table(db, 'incense_shrines'):
        return False
    return bool(
        db.execute(
            "SELECT 1 FROM incense_shrines WHERE settlement=? AND status IN ('tended','quiet') LIMIT 1",
            (settlement,),
        ).fetchone()
    )


def _has_lanterns(db, settlement):
    """
     * Has lanterns.
     *
     * Parameters: db, settlement.
    """
    if not _has_table(db, 'lantern_guilds'):
        return False
    return bool(
        db.execute(
            "SELECT 1 FROM lantern_guilds WHERE settlement=? AND status<>'dormant' LIMIT 1",
            (settlement,),
        ).fetchone()
    )


def step_fairs(db, year, seed):
    """Host seasonal shrine fairs and record attendance and local commerce."""
    sites = db.execute(
        'SELECT id,population FROM settlements WHERE population>=60 ORDER BY population DESC,id LIMIT 12'
    ).fetchall()
    for site, pop in sites:
        rng = rng_for(seed, 'shrine-fair', site, year)
        chance = 32 if _has_shrine(db, site) else 12
        if rng.randrange(100) >= chance:
            continue
        lantern = int(_has_lanterns(db, site))
        season = SEASONS[rng.randrange(len(SEASONS))]
        stalls = 4 + min(24, pop // 25) + lantern * 3
        attendance = max(15, (pop // 2) + rng.randrange(30) + lantern * 20)
        revenue = 1 + int(stalls >= 10) + lantern
        db.execute(
            '''INSERT INTO shrine_fairs(settlement,year,season,stalls,attendance,revenue,lantern_lit)
               VALUES(?,?,?,?,?,?,?)''',
            (site, year, season, stalls, attendance, revenue, lantern),
        )
        db.execute(
            'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
            (revenue, site),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'shrine-fairs-enabled'):
        return
    step_fairs(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for fid, site, yr, season, stalls, att, rev, lit in page_rows(
        db,
        '''SELECT id,settlement,year,season,stalls,attendance,revenue,lantern_lit
           FROM shrine_fairs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        flag = 'lantern-lit' if lit else 'daylight'
        print(
            f'Fair #{fid} site #{site} yr {yr} {season} [{flag}] '
            f'| {stalls} stalls | {att} visitors | rev +{rev}'
        )
