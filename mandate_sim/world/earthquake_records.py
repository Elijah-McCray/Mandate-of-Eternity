"""Recorded seismic tremors, structural damage, and aftershock logs.

Implements Sections 017, 058, and 097 of the Mandate of Eternity specification:
- Rare settlement earthquake records tracking magnitude and damage level
- Treasury repair drawdown for moderate and severe quakes
- Paginated observer inspection for earthquake records
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE earthquake_records(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    magnitude INTEGER NOT NULL CHECK(magnitude BETWEEN 1 AND 5),
    aftershocks INTEGER NOT NULL DEFAULT 0 CHECK(aftershocks>=0),
    damage_level TEXT NOT NULL CHECK(damage_level IN ('minor','moderate','severe'))
);
CREATE INDEX earthquake_records_by_site ON earthquake_records(settlement,year DESC,id DESC);
"""


def step_earthquakes(db, year, seed):
    """Roll for rare annual seismic tremors and log settlement damage."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 24').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'earthquake', site, year)
        if rng.randrange(100) >= 6:
            continue
        mag = 1 + rng.randrange(5)
        aftershocks = rng.randrange(mag + 1)
        if mag <= 2:
            dmg = 'minor'
        elif mag <= 4:
            dmg = 'moderate'
            db.execute(
                'UPDATE settlement_economy SET treasury=max(0,treasury-2) WHERE settlement=?',
                (site,),
            )
        else:
            dmg = 'severe'
            db.execute(
                'UPDATE settlement_economy SET treasury=max(0,treasury-5) WHERE settlement=?',
                (site,),
            )
        db.execute(
            '''INSERT INTO earthquake_records(settlement,year,magnitude,aftershocks,damage_level)
               VALUES(?,?,?,?,?)''',
            (site, year, mag, aftershocks, dmg),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'earthquake-records-enabled'):
        return
    step_earthquakes(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for eid, site, yr, mag, aft, dmg in page_rows(
        db,
        '''SELECT id,settlement,year,magnitude,aftershocks,damage_level
           FROM earthquake_records ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Quake #{eid} site #{site} yr {yr} [{dmg}] | mag {mag}/5 | {aft} aftershocks'
        )
