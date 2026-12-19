"""Dye works, pigment vats, and colorfast textile finishing workshops.

Implements Sections 021, 055, and 100 of the Mandate of Eternity specification:
- Settlement dye works producing indigo, madder, saffron, cinnabar, or jade dyes
- Vat quality, water-cleanliness wear, annual batch output, and revenues
- Paginated observer inspection for dye works
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE dye_works(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    pigment TEXT NOT NULL CHECK(pigment IN ('indigo','madder','saffron','cinnabar','jade_green')),
    fastness INTEGER NOT NULL DEFAULT 58 CHECK(fastness BETWEEN 10 AND 100),
    condition INTEGER NOT NULL DEFAULT 88 CHECK(condition BETWEEN 0 AND 100),
    vats_completed INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','worn','closed'))
);
"""

PIGMENTS = ('indigo', 'madder', 'saffron', 'cinnabar', 'jade_green')


def step_dyes(db, year, seed):
    """Open local dye works and process annual pigment batches."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=70 AND e.treasury>=22
             AND NOT EXISTS (SELECT 1 FROM dye_works d WHERE d.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'dye-work-new', site, year)
        if rng.randrange(100) >= 22:
            continue
        pigment = PIGMENTS[rng.randrange(len(PIGMENTS))]
        db.execute(
            '''INSERT OR IGNORE INTO dye_works
               (settlement,opened_year,pigment,fastness,condition,status)
               VALUES(?,?,?,58,88,'active')''',
            (site, year, pigment),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            fastness,
            condition,
            vats_completed
        FROM dye_works WHERE status<>'closed' ORDER BY id'''
    ).fetchall()
    for did, site, fast, cond, vats in rows:
        rng = rng_for(seed, 'dye-work-step', did, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        new_cond = max(0, min(100, cond + (2 if paid else -4)))
        if new_cond >= 30:
            vats += 1
            fast = max(10, min(100, fast + int(rng.randrange(100) < 28)))
            rev = 2 + int(fast >= 75)
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (rev, site),
            )
        status = 'closed' if new_cond == 0 else ('worn' if new_cond < 35 else 'active')
        db.execute(
            'UPDATE dye_works SET fastness=?,condition=?,vats_completed=?,status=? WHERE id=?',
            (fast, new_cond, vats, status, did),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'dye-works-enabled'):
        return
    step_dyes(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for did, site, yr, pig, fast, cond, vats, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,pigment,fastness,condition,vats_completed,status
           FROM dye_works ORDER BY vats_completed DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'DyeWork #{did} site #{site} {pig} [{status}] | fast {fast}% cond {cond}% '
            f'| {vats} vats | opened {yr}'
        )
