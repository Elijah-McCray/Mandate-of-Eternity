"""Local teahouses, rumor circulation hubs and civic hospitality revenue.

Implements Sections 028, 078 and 105 of the Mandate of Eternity specification:
- Licensed teahouses serving as everyday gathering spaces and rumor exchanges
- Patron counts, rumor volume, and local tax/coin turnover
- Paginated observer inspection for teahouses
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE local_teahouses(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    name TEXT NOT NULL,
    opened_year INTEGER NOT NULL,
    patrons_avg INTEGER NOT NULL DEFAULT 10,
    rumors_shared INTEGER NOT NULL DEFAULT 0,
    revenue_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('open','closed'))
);
CREATE INDEX teahouses_by_site ON local_teahouses(settlement,status,id DESC);
"""

NAMES = ('Willow Cup', 'Quiet Kettle', 'Corner Leaf',
         'Bridge Steam', 'Lantern Brew', 'Bamboo Bench')


def step_teahouses(db, year, seed):
    """Open local teahouses in growing settlements and record annual gathering stats."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=70
           AND (SELECT count(*) FROM local_teahouses t WHERE t.settlement=settlements.id AND t.status='open')<2
           ORDER BY population DESC,id LIMIT 8'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'tea-open', site, year)
        if rng.randrange(100) >= 24:
            continue
        tname = f'{NAMES[rng.randrange(len(NAMES))]} House'
        db.execute(
            '''INSERT INTO local_teahouses(settlement,name,opened_year,patrons_avg,status)
               VALUES(?,?,?,12,'open')''',
            (site, tname, year),
        )

    rows = db.execute(
        '''SELECT
            t.id,
            t.settlement,
            t.rumors_shared,
            t.revenue_total,
            s.population,
            s.shortage
        FROM local_teahouses t JOIN settlements s ON s.id=t.settlement
           WHERE t.status='open' ORDER BY t.id'''
    ).fetchall()
    for tid, site, rumors, rev, pop, shortage in rows:
        rng = rng_for(seed, 'tea-step', tid, year)
        patrons = max(5, min(60, pop // 8 + rng.randrange(-3, 8)))
        shared = max(1, patrons // 4) if not shortage else 1
        earned = 1 if shortage else max(1, patrons // 12)
        db.execute(
            'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
            (earned, site),
        )
        db.execute(
            '''UPDATE local_teahouses SET patrons_avg=?,rumors_shared=?,revenue_total=?
               WHERE id=?''',
            (patrons, rumors + shared, rev + earned, tid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'teahouses-enabled'):
        return
    step_teahouses(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for tid, site, name, yr, pat, rum, rev, status in page_rows(
        db,
        '''SELECT id,settlement,name,opened_year,patrons_avg,rumors_shared,revenue_total,status
           FROM local_teahouses ORDER BY rumors_shared DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'#{tid} {name} site #{site} [{status}] | patrons {pat} '
            f'| {rum} rumors | rev {rev} | opened {yr}'
        )
