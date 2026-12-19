"""Official post houses, relay horses, and dispatch-delivery logs.

Implements Sections 024, 056, and 066 of the Mandate of Eternity specification:
- Settlement post houses maintaining relay mounts and courier rosters
- On-time dispatch counts, horse readiness, and upkeep budgets
- Paginated observer inspection for post houses
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE post_houses(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    mounts INTEGER NOT NULL DEFAULT 6 CHECK(mounts>=0),
    readiness INTEGER NOT NULL DEFAULT 78 CHECK(readiness BETWEEN 0 AND 100),
    dispatches_total INTEGER NOT NULL DEFAULT 0,
    delayed_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','strained','closed'))
);
"""


def step_posts(db, year, seed):
    """Establish settlement post houses and dispatch annual official relays."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=85 AND e.treasury>=24
             AND NOT EXISTS (SELECT 1 FROM post_houses p WHERE p.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'post-house-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO post_houses(settlement,opened_year,mounts,readiness,status)
               VALUES(?,?,6,78,'active')''',
            (site, year),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            mounts,
            readiness,
            dispatches_total,
            delayed_total
        FROM post_houses WHERE status<>'closed' ORDER BY id'''
    ).fetchall()
    for pid, site, mounts, ready, disp, delayed in rows:
        rng = rng_for(seed, 'post-house-step', pid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        new_ready = max(0, min(100, ready + (3 if paid else -6)))
        if paid and mounts < 16 and rng.randrange(100) < 25:
            mounts += 1
        elif not paid and mounts > 0 and rng.randrange(100) < 20:
            mounts -= 1
        if mounts > 0 and new_ready >= 25:
            disp += 1
            if rng.randrange(100) >= min(92, 48 + new_ready // 2):
                delayed += 1
        status = 'closed' if (new_ready == 0 or mounts == 0) else (
            'strained' if new_ready < 40 else 'active')
        db.execute(
            '''UPDATE post_houses
               SET mounts=?,readiness=?,dispatches_total=?,delayed_total=?,status=?
               WHERE id=?''',
            (mounts, new_ready, disp, delayed, status, pid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'post-houses-enabled'):
        return
    step_posts(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for pid, site, yr, mounts, ready, disp, delayed, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,mounts,readiness,dispatches_total,delayed_total,status
           FROM post_houses ORDER BY dispatches_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'PostHouse #{pid} site #{site} [{status}] | {mounts} mounts ready {ready}% '
            f'| {disp} dispatches ({delayed} delayed) | opened {yr}'
        )
