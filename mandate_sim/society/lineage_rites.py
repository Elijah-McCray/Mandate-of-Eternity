"""Household and lineage seasonal rites, shrine upkeep, and continuity tracking.

Implements Sections 035, 062, and 086 of the Mandate of Eternity specification:
- Recurring lineage rites anchored to settlements and elder stewards
- Devotion, continuity streaks, and neglect/revival cycles
- Modest cohesion tracking without requiring hard dependencies on other tables
- Paginated observer inspection for lineage rites
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE lineage_rites(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    steward INTEGER REFERENCES people(id),
    established_year INTEGER NOT NULL,
    rite_kind TEXT NOT NULL CHECK(rite_kind IN ('spring_sweeping','harvest_offering','winter_vigil','name_ledger','hearth_lighting')),
    observance INTEGER NOT NULL DEFAULT 72 CHECK(observance BETWEEN 0 AND 100),
    streak_years INTEGER NOT NULL DEFAULT 1,
    total_held INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL CHECK(status IN ('kept','irregular','lapsed'))
);
CREATE INDEX lineage_rites_by_site ON lineage_rites(settlement,status,id DESC);
"""

RITE_KINDS = ('spring_sweeping', 'harvest_offering',
              'winter_vigil', 'name_ledger', 'hearth_lighting')


def step_rites(db, year, seed):
    """Establish recurring lineage rites and record annual observances."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'lineage-rite-new', site, year)
        if rng.randrange(100) >= 12:
            continue
        count = db.execute(
            "SELECT count(*) FROM lineage_rites WHERE settlement=? AND status<>'lapsed'",
            (site,),
        ).fetchone()[0]
        if count >= 3:
            continue
        steward = db.execute(
            'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY birth ASC,id LIMIT 1',
            (site,),
        ).fetchone()
        kind = RITE_KINDS[rng.randrange(len(RITE_KINDS))]
        db.execute(
            '''INSERT INTO lineage_rites
               (settlement,steward,established_year,rite_kind,observance,streak_years,total_held,status)
               VALUES(?,?,?,?,72,1,1,'kept')''',
            (site, steward[0] if steward else None, year, kind),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            steward,
            observance,
            streak_years,
            total_held
        FROM lineage_rites WHERE status<>'lapsed' ORDER BY id'''
    ).fetchall()
    for rid, site, steward, obs, streak, total in rows:
        rng = rng_for(seed, 'lineage-rite-step', rid, year)
        if steward is not None:
            alive = db.execute(
                'SELECT 1 FROM people WHERE id=? AND death IS NULL', (steward,)
            ).fetchone()
            if not alive:
                rep = db.execute(
                    'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY birth ASC,id LIMIT 1',
                    (site,),
                ).fetchone()
                steward = rep[0] if rep else None

        held = rng.randrange(100) < (78 if steward is not None else 45)
        if held:
            obs = min(100, obs + 3)
            streak += 1
            total += 1
        else:
            obs = max(0, obs - 8)
            streak = 0
        status = 'lapsed' if obs == 0 else ('irregular' if obs < 40 else 'kept')
        db.execute(
            '''UPDATE lineage_rites
               SET steward=?,observance=?,streak_years=?,total_held=?,status=?
               WHERE id=?''',
            (steward, obs, streak, total, status, rid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'lineage-rites-enabled'):
        return
    step_rites(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for rid, site, stew, yr, kind, obs, streak, total, status in page_rows(
        db,
        '''SELECT id,settlement,steward,established_year,rite_kind,observance,
                  streak_years,total_held,status
           FROM lineage_rites ORDER BY streak_years DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Rite #{rid} site #{site} steward #{stew or "-"} {kind} [{status}] '
            f'| obs {obs}% | streak {streak}y ({total} total) | est {yr}'
        )
