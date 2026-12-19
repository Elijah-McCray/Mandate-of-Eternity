"""Settlement irrigation channels, silt buildup and drought buffering.

Implements Sections 052, 099 and 106 of the Mandate of Eternity specification:
- Irrigation channels and sluice networks serving agricultural settlements
- Annual silt buildup, funded dredging/maintenance, and drought-buffer yield
- Paginated observer inspection for irrigation networks
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE irrigation_networks(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    built_year INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0),
    silt INTEGER NOT NULL DEFAULT 0 CHECK(silt BETWEEN 0 AND 100),
    condition INTEGER NOT NULL DEFAULT 85 CHECK(condition BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','silted','closed'))
);
CREATE TABLE irrigation_logs(
    network INTEGER NOT NULL REFERENCES irrigation_networks(id),
    year INTEGER NOT NULL,
    water_delivered INTEGER NOT NULL,
    silt_after INTEGER NOT NULL,
    dredged INTEGER NOT NULL CHECK(dredged IN (0,1)),
    PRIMARY KEY(network,year)
);
"""


def step_networks(db, year, seed):
    """Build new irrigation channels and maintain existing ones with annual silt dredging."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=85 AND e.treasury>=28
             AND NOT EXISTS (SELECT 1 FROM irrigation_networks n WHERE n.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'irr-new', site, year)
        if rng.randrange(100) >= 25:
            continue
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-14 WHERE settlement=? AND treasury>=28',
            (site,),
        ).rowcount:
            db.execute(
                '''INSERT OR IGNORE INTO irrigation_networks(settlement,built_year,capacity,silt,condition,status)
                   VALUES(?,?,20,5,90,'active')''',
                (site, year),
            )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            capacity,
            silt,
            condition
        FROM irrigation_networks
           WHERE status IN ('active','silted') ORDER BY id'''
    ).fetchall()
    for nid, site, cap, silt, cond in rows:
        rng = rng_for(seed, 'irr-step', nid, year)
        new_silt = min(100, silt + 4 + rng.randrange(5))
        dredged = 0
        if new_silt >= 35 and db.execute(
            'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=14',
            (site,),
        ).rowcount:
            new_silt = max(0, new_silt - 25)
            dredged = 1
            cond = min(100, cond + 3)
        else:
            cond = max(0, cond - int(new_silt >= 50) * 4)
        status = 'closed' if cond == 0 else ('silted' if new_silt >= 60 else 'active')
        delivered = max(0, (cap * (100 - new_silt)) // 100)
        if delivered >= 10:
            db.execute('UPDATE settlements SET food=food+1 WHERE id=?', (site,))
        db.execute(
            'UPDATE irrigation_networks SET silt=?,condition=?,status=? WHERE id=?',
            (new_silt, cond, status, nid),
        )
        db.execute(
            '''INSERT OR REPLACE INTO irrigation_logs(network,year,water_delivered,silt_after,dredged)
               VALUES(?,?,?,?,?)''',
            (nid, year, delivered, new_silt, dredged),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'irrigation-enabled'):
        return
    step_networks(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for nid, site, yr, cap, silt, cond, status in page_rows(
        db,
        '''SELECT id,settlement,built_year,capacity,silt,condition,status
           FROM irrigation_networks ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'#{nid} site #{site} [{status}] | cap {cap} | silt {silt}% '
            f'| cond {cond}% | built {yr}'
        )
