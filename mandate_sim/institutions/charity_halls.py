"""Civic charity halls, winter relief and orphan-care records.

Implements Sections 010, 053 and 076 of the Mandate of Eternity specification:
- Local relief halls funded by settlement treasuries during hardship or winter
- Meal/fuel distribution logs and assisted-resident counts
- Paginated observer inspection for charity halls
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE charity_halls(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    fund INTEGER NOT NULL DEFAULT 0 CHECK(fund>=0),
    assisted_total INTEGER NOT NULL DEFAULT 0,
    last_year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','empty','closed'))
);
"""


def step_halls(db, year, seed):
    """Open civic charity halls in larger towns and fund annual relief distributions."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=100 AND e.treasury>=25
             AND NOT EXISTS (SELECT 1 FROM charity_halls c WHERE c.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'charity-open', site, year)
        if rng.randrange(100) >= 25:
            continue
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-8 WHERE settlement=? AND treasury>=25',
            (site,),
        ).rowcount:
            db.execute(
                '''INSERT OR IGNORE INTO charity_halls(settlement,opened_year,fund,last_year,status)
                   VALUES(?,?,8,?,'active')''',
                (site, year, year),
            )

    rows = db.execute(
        '''SELECT
            c.id,
            c.settlement,
            c.fund,
            c.assisted_total,
            s.shortage
        FROM charity_halls c JOIN settlements s ON s.id=c.settlement
           WHERE c.status IN ('active','empty') ORDER BY c.id'''
    ).fetchall()
    for cid, site, fund, assisted, shortage in rows:
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-3 WHERE settlement=? AND treasury>=20',
            (site,),
        ).rowcount:
            fund += 3
        need = 4 if shortage > 0 else 2
        spent = min(fund, need)
        fund -= spent
        helped = spent * 3
        status = 'active' if fund > 0 else 'empty'
        db.execute(
            '''UPDATE charity_halls SET fund=?,assisted_total=?,last_year=?,status=?
               WHERE id=?''',
            (fund, assisted + helped, year, status, cid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'charity-halls-enabled'):
        return
    step_halls(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for cid, site, yr, fund, assisted, lyr, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,fund,assisted_total,last_year,status
           FROM charity_halls ORDER BY assisted_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Hall #{cid} site #{site} [{status}] | fund {fund} '
            f'| {assisted} assisted | opened {yr}, yr {lyr}'
        )
