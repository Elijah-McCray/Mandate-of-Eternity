"""Neighborhood elder councils, mediation logs, and local harmony tracking.

Implements Sections 036, 056, and 070 of the Mandate of Eternity specification:
- Informal councils of village/town elders mediating everyday disputes
- Cohesion, seat continuity, and annual mediation logs
- Automatic replacement of deceased chairs from senior living residents
- Paginated observer inspection for elder councils
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE elder_councils(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    formed_year INTEGER NOT NULL,
    chair_person INTEGER REFERENCES people(id),
    seats INTEGER NOT NULL DEFAULT 5 CHECK(seats BETWEEN 3 AND 11),
    harmony INTEGER NOT NULL DEFAULT 72 CHECK(harmony BETWEEN 0 AND 100),
    mediations_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('respected','divided','dormant'))
);
"""


def step_councils(db, year, seed):
    """Form neighborhood elder councils and record annual mediations."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=45
             AND NOT EXISTS (SELECT 1 FROM elder_councils c WHERE c.settlement=settlements.id)
           ORDER BY population DESC,id LIMIT 8'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'elder-council-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        chair = db.execute(
            'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY birth ASC,id LIMIT 1',
            (site,),
        ).fetchone()
        seats = 3 + rng.randrange(3) * 2
        db.execute(
            '''INSERT OR IGNORE INTO elder_councils(settlement,formed_year,chair_person,seats,harmony,status)
               VALUES(?,?,?,?,72,'respected')''',
            (site, year, chair[0] if chair else None, seats),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            chair_person,
            harmony,
            mediations_total
        FROM elder_councils WHERE status<>'dormant' ORDER BY id'''
    ).fetchall()
    for cid, site, chair, harmony, med in rows:
        rng = rng_for(seed, 'elder-council-step', cid, year)
        if chair is not None:
            alive = db.execute(
                'SELECT 1 FROM people WHERE id=? AND death IS NULL', (chair,)
            ).fetchone()
            if not alive:
                rep = db.execute(
                    'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY birth ASC,id LIMIT 1',
                    (site,),
                ).fetchone()
                chair = rep[0] if rep else None
        if rng.randrange(100) < 58:
            med += 1
            harmony = min(100, harmony + (3 if chair is not None else 1))
        else:
            harmony = max(0, harmony - 4)
        status = 'dormant' if harmony == 0 else ('divided' if harmony < 38 else 'respected')
        db.execute(
            '''UPDATE elder_councils
               SET chair_person=?,harmony=?,mediations_total=?,status=?
               WHERE id=?''',
            (chair, harmony, med, status, cid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'elder-councils-enabled'):
        return
    step_councils(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for cid, site, yr, chair, seats, harmony, med, status in page_rows(
        db,
        '''SELECT id,settlement,formed_year,chair_person,seats,harmony,mediations_total,status
           FROM elder_councils ORDER BY mediations_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Council #{cid} site #{site} chair #{chair or "-"} [{status}] '
            f'| {seats} seats | harmony {harmony}% | {med} mediations | yr {yr}'
        )
