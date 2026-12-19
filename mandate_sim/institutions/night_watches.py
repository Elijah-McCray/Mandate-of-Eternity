"""Night-watch drum towers, lantern rounds, and fire-prevention patrols.

Implements Sections 028, 056, and 068 of the Mandate of Eternity specification:
- Settlement night-watch squads keeping lanterns, gongs, and fire buckets
- Annual night rounds, fires spotted early, and coverage reliability
- Paginated observer inspection for night watches
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE night_watches(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    formed_year INTEGER NOT NULL,
    watchmen INTEGER NOT NULL DEFAULT 6 CHECK(watchmen>0),
    reliability INTEGER NOT NULL DEFAULT 72 CHECK(reliability BETWEEN 0 AND 100),
    rounds_total INTEGER NOT NULL DEFAULT 0,
    fires_averted INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('alert','slack','disbanded'))
);
"""


def step_watches(db, year, seed):
    """Form local night-watch squads and log annual lantern rounds and fire checks."""
    sites = db.execute(
        '''SELECT
            id,
            population
        FROM settlements WHERE population>=60
             AND NOT EXISTS (SELECT 1 FROM night_watches n WHERE n.settlement=settlements.id)
           ORDER BY population DESC,id LIMIT 8'''
    ).fetchall()
    for site, pop in sites:
        rng = rng_for(seed, 'night-watch-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO night_watches(settlement,formed_year,watchmen,reliability,status)
               VALUES(?,?,?,?, 'alert')''',
            (site, year, max(4, min(24, pop // 30)), 72),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            reliability,
            rounds_total,
            fires_averted
        FROM night_watches WHERE status<>'disbanded' ORDER BY id'''
    ).fetchall()
    for wid, site, rel, rounds, averted in rows:
        rng = rng_for(seed, 'night-watch-step', wid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=12',
                (site,),
            ).rowcount
        )
        new_rel = max(0, min(100, rel + (2 if paid else -5)))
        if new_rel >= 20:
            rounds += 1
            if rng.randrange(100) < 20 and rng.randrange(100) < (35 + new_rel // 2):
                averted += 1
        status = 'disbanded' if new_rel == 0 else ('slack' if new_rel < 40 else 'alert')
        db.execute(
            '''UPDATE night_watches
               SET reliability=?,rounds_total=?,fires_averted=?,status=?
               WHERE id=?''',
            (new_rel, rounds, averted, status, wid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'night-watches-enabled'):
        return
    step_watches(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for wid, site, yr, men, rel, rounds, averted, status in page_rows(
        db,
        '''SELECT id,settlement,formed_year,watchmen,reliability,rounds_total,fires_averted,status
           FROM night_watches ORDER BY rounds_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Watch #{wid} site #{site} [{status}] | {men} men | rel {rel}% '
            f'| {rounds} rounds, {averted} fires averted | yr {yr}'
        )
