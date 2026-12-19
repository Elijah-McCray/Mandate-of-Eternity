"""Ancestral graveyard registers, stele upkeep, and memorial plot tracking.

Implements Sections 036, 062, and 086 of the Mandate of Eternity specification:
- Settlement burial grounds maintaining interment counts and plot capacity
- Caretaker upkeep, stone-tablet condition, and memorial observance
- Paginated observer inspection for graveyard registers
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE graveyard_registers(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    consecrated_year INTEGER NOT NULL,
    plots_total INTEGER NOT NULL DEFAULT 80 CHECK(plots_total>0),
    interred_count INTEGER NOT NULL DEFAULT 0 CHECK(interred_count>=0),
    upkeep INTEGER NOT NULL DEFAULT 75 CHECK(upkeep BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('tended','crowded','overgrown','full'))
);
"""


def step_registers(db, year, seed):
    """Establish settlement graveyard registers and tally annual interments."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=40
             AND NOT EXISTS (SELECT 1 FROM graveyard_registers g WHERE g.settlement=settlements.id)
           ORDER BY population DESC,id LIMIT 8'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'graveyard-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO graveyard_registers
               (settlement,consecrated_year,plots_total,interred_count,upkeep,status)
               VALUES(?,?,80,0,75,'tended')''',
            (site, year),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            plots_total,
            interred_count,
            upkeep
        FROM graveyard_registers ORDER BY id'''
    ).fetchall()
    for gid, site, cap, interred, upkeep in rows:
        rng = rng_for(seed, 'graveyard-step', gid, year)
        deaths = db.execute(
            'SELECT count(*) FROM people WHERE home=? AND death=?',
            (site, year),
        ).fetchone()[0]
        new_interred = min(cap, interred + deaths +
                           (1 if (deaths == 0 and rng.randrange(100) < 35) else 0))
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=12',
                (site,),
            ).rowcount
        )
        new_upkeep = max(0, min(100, upkeep + (2 if paid else -4)))
        if new_interred >= cap:
            status = 'full'
        elif new_upkeep < 35:
            status = 'overgrown'
        elif (new_interred * 100) // cap >= 80:
            status = 'crowded'
        else:
            status = 'tended'
        db.execute(
            '''UPDATE graveyard_registers
               SET interred_count=?,upkeep=?,status=?
               WHERE id=?''',
            (new_interred, new_upkeep, status, gid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'graveyard-registers-enabled'):
        return
    step_registers(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for gid, site, yr, cap, interred, upkeep, status in page_rows(
        db,
        '''SELECT id,settlement,consecrated_year,plots_total,interred_count,upkeep,status
           FROM graveyard_registers ORDER BY interred_count DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Graveyard #{gid} site #{site} [{status}] | {interred}/{cap} plots '
            f'| upkeep {upkeep}% | est {yr}'
        )
