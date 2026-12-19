"""Periodic civic census rolls recording households, practitioners, and accuracy.

Implements Sections 027, 056, and 066 of the Mandate of Eternity specification:
- Multi-year settlement census surveys counting living residents and cultivators
- Accuracy rating affected by local governance stability and treasury funding
- Historical series enabling longitudinal observer comparisons
- Paginated observer inspection for civic census rolls
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE civic_census_rolls(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    recorded_population INTEGER NOT NULL CHECK(recorded_population>=0),
    recorded_cultivators INTEGER NOT NULL DEFAULT 0 CHECK(recorded_cultivators>=0),
    households_est INTEGER NOT NULL DEFAULT 0 CHECK(households_est>=0),
    accuracy INTEGER NOT NULL DEFAULT 80 CHECK(accuracy BETWEEN 20 AND 100),
    UNIQUE(settlement,year)
);
CREATE INDEX civic_census_by_site ON civic_census_rolls(settlement,year DESC);
"""


def step_censuses(db, year, seed):
    """Conduct periodic civic census surveys across settlements."""
    if year % 5 != 0:
        return
    sites = db.execute(
        '''SELECT
            s.id,
            s.population,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           ORDER BY s.id'''
    ).fetchall()
    for site, pop, treas in sites:
        rng = rng_for(seed, 'civic-census', site, year)
        paid = bool(
            treas >= 12 and
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=12',
                (site,),
            ).rowcount
        )
        accuracy = (82 + rng.randrange(16)) if paid else (58 + rng.randrange(20))
        accuracy = max(20, min(100, accuracy))
        jitter = (100 - accuracy) // 4
        delta = rng.randint(-jitter, jitter) if jitter > 0 else 0
        rec_pop = max(0, pop + delta)
        cult_row = db.execute(
            'SELECT count(*) FROM people WHERE home=? AND death IS NULL AND realm>=1',
            (site,),
        ).fetchone()
        cult = cult_row[0] if cult_row else 0
        households = max(1, rec_pop // 4) if rec_pop > 0 else 0
        db.execute(
            '''INSERT OR IGNORE INTO civic_census_rolls
               (settlement,year,recorded_population,recorded_cultivators,households_est,accuracy)
               VALUES(?,?,?,?,?,?)''',
            (site, year, rec_pop, cult, households, accuracy),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'civic-censuses-enabled'):
        return
    step_censuses(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for cid, site, yr, pop, cult, hh, acc in page_rows(
        db,
        '''SELECT id,settlement,year,recorded_population,recorded_cultivators,households_est,accuracy
           FROM civic_census_rolls ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Census #{cid} site #{site} yr {yr} | pop {pop} (~{hh} hh) '
            f'| {cult} cultivators | accuracy {acc}%'
        )
