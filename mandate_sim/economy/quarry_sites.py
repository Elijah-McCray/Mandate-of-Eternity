"""Stone quarry sites, masonry blocks, and reserve depletion tracking.

Implements Sections 021, 055, and 101 of the Mandate of Eternity specification:
- Surveyed limestone, granite, slate, marble, and jadeite quarry sites
- Reserve tracking, safety condition, cut-block output, and revenues
- Depletion and closure when reserves are exhausted
- Paginated observer inspection for stone quarries
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE quarry_sites(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    stone_kind TEXT NOT NULL CHECK(stone_kind IN ('limestone','granite','slate','marble','jadeite')),
    reserve INTEGER NOT NULL DEFAULT 85 CHECK(reserve BETWEEN 0 AND 100),
    safety INTEGER NOT NULL DEFAULT 78 CHECK(safety BETWEEN 0 AND 100),
    blocks_cut INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','cautious','depleted','closed'))
);
"""

STONES = ('limestone', 'granite', 'slate', 'marble', 'jadeite')


def step_quarries(db, year, seed):
    """Open stone quarry sites and record annual cutting and safety upkeep."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=70 AND e.treasury>=24
             AND NOT EXISTS (SELECT 1 FROM quarry_sites q WHERE q.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'quarry-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        stone = STONES[rng.randrange(len(STONES))]
        db.execute(
            '''INSERT OR IGNORE INTO quarry_sites
               (settlement,opened_year,stone_kind,reserve,safety,status)
               VALUES(?,?,?,85,78,'active')''',
            (site, year, stone),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            reserve,
            safety,
            blocks_cut
        FROM quarry_sites WHERE status NOT IN ('depleted','closed') ORDER BY id'''
    ).fetchall()
    for qid, site, res, safety, blocks in rows:
        rng = rng_for(seed, 'quarry-step', qid, year)
        cut = 2 + rng.randrange(4)
        new_res = max(0, res - cut)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=15',
                (site,),
            ).rowcount
        )
        new_safety = max(0, min(100, safety + (2 if paid else -5)))
        if new_safety >= 25:
            blocks += cut
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+2 WHERE settlement=?',
                (site,),
            )
        if new_res == 0:
            status = 'depleted'
        elif new_safety == 0:
            status = 'closed'
        elif new_safety < 40:
            status = 'cautious'
        else:
            status = 'active'
        db.execute(
            '''UPDATE quarry_sites SET reserve=?,safety=?,blocks_cut=?,status=?
               WHERE id=?''',
            (new_res, new_safety, blocks, status, qid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'quarry-sites-enabled'):
        return
    step_quarries(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for qid, site, yr, stone, res, safety, blocks, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,stone_kind,reserve,safety,blocks_cut,status
           FROM quarry_sites ORDER BY blocks_cut DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Quarry #{qid} site #{site} {stone} [{status}] | reserve {res}% safety {safety}% '
            f'| {blocks} blocks | opened {yr}'
        )
