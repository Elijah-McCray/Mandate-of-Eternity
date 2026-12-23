"""Municipal water well clearing, stone relining, and deepening repair logs.

Implements Sections 008, 020, and 076 of the Mandate of Eternity specification:
- Logs `well_repair_logs` tracking repair spend and outcome (`restored`,
  `partial`, `unfunded`).
- Triggered directly when `water_wells` report dry or contaminated states.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE well_repair_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    mason INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    cost_spent INTEGER NOT NULL CHECK(cost_spent>=0),
    outcome TEXT NOT NULL CHECK(outcome IN ('restored','partial','unfunded'))
);
CREATE INDEX wrl_by_site_yr ON well_repair_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class WellRepairEntry:
    """Compact summary of a municipal well repair entry."""
    cost_spent: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_well_repairs(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_wells = _has_table(db, 'water_wells')
    for (site_id,) in sites:
        rng = rng_for(seed, 'well-repair', site_id, year)
        bad_well = bool(
            has_wells
            and db.execute(
                "SELECT 1 FROM water_wells WHERE settlement=? AND status IN ('dry','contaminated')",
                (site_id,),
            ).fetchone()
        )
        if not bad_well and rng.randrange(100) >= 16:
            continue
        mason = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not mason:
            continue
        pid = mason[0]
        roll = rng.randrange(100)
        if roll >= 44:
            outcome = 'restored'
            cost = 8 + rng.randrange(12)
        elif roll >= 18:
            outcome = 'partial'
            cost = 4 + rng.randrange(8)
        else:
            outcome = 'unfunded'
            cost = 0
        db.execute(
            '''INSERT INTO well_repair_logs(settlement,mason,year,cost_spent,outcome)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, cost, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'well-repairs-enabled'):
        return
    _step_well_repairs(world.db, year, world.seed)


def inspect(db, page=1):
    """Display municipal water well clearing and repair logs."""
    for wid, site_id, pid, yr, cost, out in page_rows(
        db,
        '''SELECT id,settlement,mason,year,cost_spent,outcome
           FROM well_repair_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'WellRepair #{wid} | site #{site_id} mason #{pid} yr {yr} | '
            f'coin={cost} ({out})'
        )
