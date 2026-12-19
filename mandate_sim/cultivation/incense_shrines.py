"""Incense shrines, offerings, devotion cycles, and ambient qi-calm effects.

Implements Sections 048, 062, and 086 of the Mandate of Eternity specification:
- Roadside and courtyard incense shrines tended by local settlements or sects
- Offering tallies, incense smoke purity, and devotion levels
- Upkeep and weathering decay with neglect/revival transitions
- Paginated observer inspection for incense shrines
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE incense_shrines(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    built_year INTEGER NOT NULL,
    dedication TEXT NOT NULL CHECK(dedication IN ('mountain_god','river_lord','ancestors','hearth','dawn_star')),
    devotion INTEGER NOT NULL DEFAULT 60 CHECK(devotion BETWEEN 0 AND 100),
    condition INTEGER NOT NULL DEFAULT 88 CHECK(condition BETWEEN 0 AND 100),
    offerings_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('tended','quiet','weathered','abandoned'))
);
CREATE INDEX incense_shrines_by_site ON incense_shrines(settlement,status,id DESC);
"""

DEDICATIONS = ('mountain_god', 'river_lord', 'ancestors', 'hearth', 'dawn_star')


def step_shrines(db, year, seed):
    """Build incense shrines and track annual offerings and devotion."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'incense-shrine-new', site, year)
        if rng.randrange(100) >= 14:
            continue
        count = db.execute(
            "SELECT count(*) FROM incense_shrines WHERE settlement=? AND status<>'abandoned'",
            (site,),
        ).fetchone()[0]
        if count >= 2:
            continue
        ded = DEDICATIONS[rng.randrange(len(DEDICATIONS))]
        db.execute(
            '''INSERT INTO incense_shrines(settlement,built_year,dedication,devotion,condition,status)
               VALUES(?,?,?,60,88,'tended')''',
            (site, year, ded),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            devotion,
            condition,
            offerings_total
        FROM incense_shrines WHERE status<>'abandoned' ORDER BY id'''
    ).fetchall()
    for sid, site, dev, cond, off in rows:
        rng = rng_for(seed, 'incense-shrine-step', sid, year)
        if rng.randrange(100) < 62:
            off += 1
            dev = min(100, dev + 2)
            cond = min(100, cond + 1)
        else:
            dev = max(0, dev - 3)
            cond = max(0, cond - 3)
        if cond == 0:
            status = 'abandoned'
        elif cond < 35:
            status = 'weathered'
        elif dev < 35:
            status = 'quiet'
        else:
            status = 'tended'
        db.execute(
            '''UPDATE incense_shrines
               SET devotion=?,condition=?,offerings_total=?,status=?
               WHERE id=?''',
            (dev, cond, off, status, sid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'incense-shrines-enabled'):
        return
    step_shrines(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for sid, site, yr, ded, dev, cond, off, status in page_rows(
        db,
        '''SELECT id,settlement,built_year,dedication,devotion,condition,offerings_total,status
           FROM incense_shrines ORDER BY offerings_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Shrine #{sid} site #{site} {ded} [{status}] | dev {dev}% cond {cond}% '
            f'| {off} offerings | built {yr}'
        )
