"""Seasonal traveling fairs, itinerant performers and local folk customs.

Implements Sections 028, 078 and 108 of the Mandate of Eternity specification:
- Itinerant troupes (storytellers, puppeteers, acrobats, herbal peddlers)
- Annual stops across settlements generating local trade and entertainment
- Paginated observer inspection for troupe visits
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE traveling_troupe_visits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    troupe_kind TEXT NOT NULL CHECK(troupe_kind IN (
        'storytellers','shadow_puppets','acrobats','peddlers','musicians'
    )),
    audience INTEGER NOT NULL CHECK(audience>=0),
    coin_turnover INTEGER NOT NULL DEFAULT 0 CHECK(coin_turnover>=0),
    reception INTEGER NOT NULL CHECK(reception BETWEEN 1 AND 100)
);
CREATE INDEX troupe_visits_by_site ON traveling_troupe_visits(settlement,year DESC,id DESC);
"""

TROUPES = ('storytellers', 'shadow_puppets', 'acrobats', 'peddlers', 'musicians')


def step_fairs(db, year, seed):
    """Record annual traveling-troupe visits in active, non-starving settlements."""
    sites = db.execute(
        '''SELECT id,population FROM settlements WHERE population>=60 AND shortage=0
           ORDER BY id LIMIT 12'''
    ).fetchall()
    for site, pop in sites:
        rng = rng_for(seed, 'troupe-visit', site, year)
        if rng.randrange(100) >= 35:
            continue
        tkind = TROUPES[rng.randrange(len(TROUPES))]
        aud = max(10, (pop * (25 + rng.randrange(30))) // 100)
        turn = max(1, aud // 15)
        rec = max(20, min(100, 40 + rng.randrange(55)))
        db.execute(
            '''INSERT INTO traveling_troupe_visits(settlement,year,troupe_kind,audience,coin_turnover,reception)
               VALUES(?,?,?,?,?,?)''',
            (site, year, tkind, aud, turn, rec),
        )
        db.execute(
            'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
            (max(1, turn // 2), site),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'seasonal-fairs-enabled'):
        return
    step_fairs(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """
     * Inspect.
     *
     * Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,settlement,year,troupe_kind,audience,coin_turnover,reception
                 FROM traveling_troupe_visits WHERE settlement=? ORDER BY year DESC,id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,settlement,year,troupe_kind,audience,coin_turnover,reception
                 FROM traveling_troupe_visits ORDER BY year DESC,id DESC'''
        args = ()
    for vid, s_id, yr, tkind, aud, turn, rec in page_rows(db, sql, args, page):
        print(
            f'#{vid} site #{s_id} yr {yr} [{tkind}] | audience {aud} '
            f'| turnover {turn} | reception {rec}%'
        )
