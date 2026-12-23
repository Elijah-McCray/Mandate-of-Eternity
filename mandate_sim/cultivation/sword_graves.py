"""Sword graves, memorial blade mounds, and residual-intent comprehension sites.

Implements Sections 048, 073, and 092 of the Mandate of Eternity specification:
- Memorial blade mounds established by martial sects and wandering swordsmen
- Residual blade-intent resonance, weathering, and pilgrimage visit counters
- Periodic insight gains for young swordsmen visiting high-resonance mounds
- Paginated observer inspection for sword graves
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE sword_graves(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    organization INTEGER REFERENCES organizations(id),
    founded_year INTEGER NOT NULL,
    blades_interred INTEGER NOT NULL DEFAULT 3 CHECK(blades_interred>=0),
    resonance INTEGER NOT NULL DEFAULT 55 CHECK(resonance BETWEEN 0 AND 100),
    pilgrims_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('resonant','quiet','rusted','forgotten'))
);
CREATE INDEX sword_graves_by_site ON sword_graves(settlement,status,id DESC);
"""


def step_graves(db, year, seed):
    """Establish sword graves, inter retired blades, and log pilgrim visits."""
    sites = db.execute(
        '''SELECT
            id,
            qi
        FROM settlements WHERE qi>=32
             AND (SELECT count(*) FROM sword_graves g
                  WHERE g.settlement=settlements.id AND g.status<>'forgotten')<1
           ORDER BY qi DESC,id LIMIT 8'''
    ).fetchall()
    for site, qi in sites:
        rng = rng_for(seed, 'sword-grave-new', site, year)
        if rng.randrange(100) >= 12:
            continue
        org = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site,),
        ).fetchone()
        db.execute(
            '''INSERT INTO sword_graves(settlement,organization,founded_year,blades_interred,resonance,status)
               VALUES(?,?,?,?,?,'resonant')''',
            (site, org[0] if org else None, year, 3 + rng.randrange(5), min(100, 48 + qi // 2)),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            blades_interred,
            resonance,
            pilgrims_total
        FROM sword_graves WHERE status<>'forgotten' ORDER BY id'''
    ).fetchall()
    for gid, site, blades, res, pilgrims in rows:
        rng = rng_for(seed, 'sword-grave-step', gid, year)
        if rng.randrange(100) < 16:
            blades += 1
            res = min(100, res + 4)
        else:
            res = max(0, res - 1)

        if res >= 35 and rng.randrange(100) < 48:
            pilgrims += 1
            if res >= 65:
                disciple = db.execute(
                    '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=1 AND realm<10
                       ORDER BY realm ASC,id LIMIT 1''',
                    (site,),
                ).fetchone()
                if disciple:
                    db.execute(
                        'UPDATE people SET progress=progress+1 WHERE id=? AND realm<10',
                        (disciple[0],),
                    )
        if res == 0:
            status = 'forgotten'
        elif res < 25:
            status = 'rusted'
        elif res < 50:
            status = 'quiet'
        else:
            status = 'resonant'
        db.execute(
            '''UPDATE sword_graves
               SET blades_interred=?,resonance=?,pilgrims_total=?,status=?
               WHERE id=?''',
            (blades, res, pilgrims, status, gid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'sword-graves-enabled'):
        return
    step_graves(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for gid, site, oid, yr, blades, res, pilg, status in page_rows(
        db,
        '''SELECT id,settlement,organization,founded_year,blades_interred,
                  resonance,pilgrims_total,status
           FROM sword_graves ORDER BY resonance DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SwordGrave #{gid} site #{site} org #{oid or "-"} [{status}] '
            f'| {blades} blades | res {res}% | {pilg} pilgrims | yr {yr}'
        )
