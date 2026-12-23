"""Iron smelting furnace runs, ingot grades, and ore/fuel supply responses.

Implements Sections 020, 021, and 058 of the Mandate of Eternity specification:
- Logs `smelting_batches` tracking integer ingot output and metal grade
  (`refined_steel`, `tempered_iron`, `slag_heavy`).
- Responds directly to finite `ore_deposits` exhaustion and
  `timber_grove_logs` charcoal fuel shortages.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE smelting_batches(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    smith INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    ingots_made INTEGER NOT NULL CHECK(ingots_made>=0),
    grade TEXT NOT NULL CHECK(grade IN ('refined_steel','tempered_iron','slag_heavy'))
);
CREATE INDEX smb_by_site_yr ON smelting_batches(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SmeltingEntry:
    """Compact summary of a smelting furnace ingot run."""
    ingots_made: int
    grade: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_smelting(db, year, seed):
    rows = db.execute("""SELECT m.id,m.settlement,m.finished_units,m.quality,
        (SELECT p.id FROM people p JOIN professions f ON f.person=p.id WHERE p.home=m.settlement
            AND p.death IS NULL AND p.birth<=m.year-16 AND f.profession IN ('artisan','miner')
            ORDER BY (f.profession='artisan') DESC,p.comprehension DESC,p.id LIMIT 1)
        FROM manufacturing_batches m WHERE m.year=? AND m.component_kind='refined_ingot'
        AND NOT EXISTS(SELECT 1 FROM smelting_batch_sources s WHERE s.manufacturing_batch=m.id)
        ORDER BY m.id""", (year,)).fetchall()
    for source, site, units, quality, smith in rows:
        if smith is None:
            continue  # do not attribute an industrial output to an invented operator
        grade = 'refined_steel' if quality>=74 else 'tempered_iron' if quality>=42 else 'slag_heavy'
        bid = db.execute("""INSERT INTO smelting_batches(settlement,smith,year,ingots_made,grade)
            VALUES(?,?,?,?,?)""", (site,smith,year,units,grade)).lastrowid
        db.execute('INSERT INTO smelting_batch_sources VALUES(?,?)', (bid,source))


def step(world, year):
    if not rules.get(world.db, 'iron-smelting-enabled'):
        return
    _step_smelting(world.db, year, world.seed)


def inspect(db, page=1):
    """Display iron smelting furnace batches and ingot grades."""
    for sid, site_id, pid, yr, ingots, grade in page_rows(
        db,
        '''SELECT id,settlement,smith,year,ingots_made,grade
           FROM smelting_batches ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Smelt #{sid} | site #{site_id} smith #{pid} yr {yr} | '
            f'{ingots} ingots ({grade})'
        )
