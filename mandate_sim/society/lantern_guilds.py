"""Lantern-making guilds supplying night markets, festivals, and river vigils.

Implements Sections 035, 055, and 086 of the Mandate of Eternity specification:
- Craft guilds producing paper, silk, bamboo, or river lanterns
- Craftsmanship rating, seasonal demand, and festival revenue logs
- Paginated observer inspection for lantern guilds
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE lantern_guilds(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    style TEXT NOT NULL CHECK(style IN ('paper_lotus','silk_palace','bamboo_frame','river_float')),
    craft INTEGER NOT NULL DEFAULT 60 CHECK(craft BETWEEN 10 AND 100),
    festivals_supplied INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('flourishing','steady','dormant'))
);
"""

STYLES = ('paper_lotus', 'silk_palace', 'bamboo_frame', 'river_float')


def step_guilds(db, year, seed):
    """Establish settlement lantern guilds and record annual festival supplies."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=65
             AND NOT EXISTS (SELECT 1 FROM lantern_guilds g WHERE g.settlement=settlements.id)
           ORDER BY population DESC,id LIMIT 8'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'lantern-guild-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        style = STYLES[rng.randrange(len(STYLES))]
        db.execute(
            '''INSERT OR IGNORE INTO lantern_guilds(settlement,founded_year,style,craft,status)
               VALUES(?,?,?,60,'steady')''',
            (site, year, style),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            craft,
            festivals_supplied
        FROM lantern_guilds WHERE status<>'dormant' ORDER BY id'''
    ).fetchall()
    for gid, site, craft, fest in rows:
        rng = rng_for(seed, 'lantern-guild-step', gid, year)
        if rng.randrange(100) < 58:
            fest += 1
            craft = max(10, min(100, craft + int(rng.randrange(100) < 35)))
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+1 WHERE settlement=?',
                (site,),
            )
        else:
            craft = max(10, craft - 2)
        status = 'dormant' if craft <= 15 else ('flourishing' if craft >= 78 else 'steady')
        db.execute(
            'UPDATE lantern_guilds SET craft=?,festivals_supplied=?,status=? WHERE id=?',
            (craft, fest, status, gid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'lantern-guilds-enabled'):
        return
    step_guilds(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for gid, site, yr, style, craft, fest, status in page_rows(
        db,
        '''SELECT id,settlement,founded_year,style,craft,festivals_supplied,status
           FROM lantern_guilds ORDER BY festivals_supplied DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'LanternGuild #{gid} site #{site} {style} [{status}] | craft {craft}% '
            f'| {fest} festivals | yr {yr}'
        )
