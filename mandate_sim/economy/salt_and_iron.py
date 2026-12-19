"""Strategic commodity works: salt pans, iron smelters, lime kilns and clay pits.

Implements Sections 020, 055 and 058 of the Mandate of Eternity specification:
- Industrial extraction/refinement sites per settlement with finite reserve indices
- Annual output, revenue, reserve depletion, and status transitions
- Paginated observer inspection for commodity works
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE commodity_works(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    kind TEXT NOT NULL CHECK(kind IN ('salt_pan','iron_smelter','lime_kiln','clay_pit','coal_seam')),
    opened_year INTEGER NOT NULL,
    reserve INTEGER NOT NULL DEFAULT 100 CHECK(reserve BETWEEN 0 AND 100),
    output_total INTEGER NOT NULL DEFAULT 0,
    revenue_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','low','exhausted'))
);
CREATE INDEX commodity_works_by_site ON commodity_works(settlement,status,id DESC);
"""

KINDS = ('salt_pan', 'iron_smelter', 'lime_kiln', 'clay_pit', 'coal_seam')


def step_works(db, year, seed):
    """Open new strategic commodity works and operate active extraction sites."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=90
           AND (SELECT count(*) FROM commodity_works w
                WHERE w.settlement=settlements.id AND w.status<>'exhausted')<2
           ORDER BY population DESC,id LIMIT 8'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'comm-open', site, year)
        if rng.randrange(100) >= 20:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        db.execute(
            '''INSERT INTO commodity_works(settlement,kind,opened_year,reserve,status)
               VALUES(?,?,?,100,'active')''',
            (site, kind, year),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            kind,
            reserve,
            output_total,
            revenue_total
        FROM commodity_works WHERE status IN ('active','low') ORDER BY id'''
    ).fetchall()
    for wid, site, kind, reserve, out_tot, rev_tot in rows:
        rng = rng_for(seed, 'comm-step', wid, year)
        units = 1 + rng.randrange(3)
        depl = 2 + units
        new_res = max(0, reserve - depl)
        rev = units * 2
        if kind == 'iron_smelter':
            db.execute(
                'UPDATE settlement_economy SET ore=ore+1,treasury=treasury+? WHERE settlement=?', (rev, site))
        else:
            db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (rev, site))
        status = 'exhausted' if new_res == 0 else ('low' if new_res < 25 else 'active')
        db.execute(
            '''UPDATE commodity_works SET reserve=?,output_total=?,revenue_total=?,status=?
               WHERE id=?''',
            (new_res, out_tot + units, rev_tot + rev, status, wid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'commodity-works-enabled'):
        return
    step_works(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,settlement,kind,opened_year,reserve,output_total,revenue_total,status
                 FROM commodity_works WHERE settlement=? ORDER BY id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,settlement,kind,opened_year,reserve,output_total,revenue_total,status
                 FROM commodity_works ORDER BY id DESC'''
        args = ()
    for wid, s_id, kind, yr, res, out_t, rev_t, status in page_rows(db, sql, args, page):
        print(
            f'#{wid} site #{s_id} {kind} [{status}] | reserve {res}% '
            f'| out {out_t} rev {rev_t} | opened {yr}'
        )
