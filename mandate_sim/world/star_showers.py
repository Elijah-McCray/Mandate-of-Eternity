"""Meteor showers, celestial omens, and observed sky-event records.

Implements Sections 017, 076, and 093 of the Mandate of Eternity specification:
- Rare annual meteor showers recorded across settlements with clear skies
- Brilliance rating, duration, and minor inspiration gains for high-brilliance falls
- Paginated observer inspection for star-shower records
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE star_shower_records(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    brilliance INTEGER NOT NULL CHECK(brilliance BETWEEN 1 AND 5),
    constellation TEXT NOT NULL CHECK(constellation IN ('azure_dragon','vermilion_bird','white_tiger','black_tortoise','crane_wing')),
    fragments_found INTEGER NOT NULL DEFAULT 0 CHECK(fragments_found>=0),
    interpreted_as TEXT NOT NULL CHECK(interpreted_as IN ('auspicious','neutral','warning'))
);
CREATE INDEX star_showers_by_site ON star_shower_records(settlement,year DESC,id DESC);
"""

CONSTELLATIONS = ('azure_dragon', 'vermilion_bird', 'white_tiger', 'black_tortoise', 'crane_wing')


def step_showers(db, year, seed):
    """Record rare meteor showers and any recovered sky-iron fragments."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 20').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'star-shower', site, year)
        if rng.randrange(100) >= 8:
            continue
        brill = 1 + rng.randrange(5)
        const = CONSTELLATIONS[rng.randrange(len(CONSTELLATIONS))]
        frags = 1 if (brill >= 4 and rng.randrange(100) < 40) else 0
        interp = 'auspicious' if brill >= 4 else ('warning' if rng.randrange(100) < 25 else 'neutral')
        db.execute(
            '''INSERT INTO star_shower_records
               (settlement,year,brilliance,constellation,fragments_found,interpreted_as)
               VALUES(?,?,?,?,?,?)''',
            (site, year, brill, const, frags, interp),
        )
        if brill >= 4:
            watcher = db.execute(
                '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=1 AND realm<4
                   ORDER BY realm DESC,id LIMIT 1''',
                (site,),
            ).fetchone()
            if watcher:
                db.execute(
                    'UPDATE people SET progress=progress+1 WHERE id=? AND realm<4',
                    (watcher[0],),
                )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'star-showers-enabled'):
        return
    step_showers(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for sid, site, yr, brill, const, frags, interp in page_rows(
        db,
        '''SELECT id,settlement,year,brilliance,constellation,fragments_found,interpreted_as
           FROM star_shower_records ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Shower #{sid} site #{site} yr {yr} {const} [{interp}] '
            f'| brill {brill}/5 | {frags} fragments'
        )
