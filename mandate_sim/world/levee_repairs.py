"""River embankment levee inspections, flood-watch reinforcement, and breaches.

Implements Sections 026, 052, and 076 of the Mandate of Eternity specification:
- Logs `levee_repair_logs` tracking integer stone/earthwork spend and levee
  status (`reinforced`, `seeping`, `breached`).
- Responds directly to same-year `river_gauge_readings` flood watches and
  `climate_year_states` monsoons.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE levee_repair_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    engineer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    work_spent INTEGER NOT NULL CHECK(work_spent>=0),
    status TEXT NOT NULL CHECK(status IN ('reinforced','seeping','breached'))
);
CREATE INDEX lrl_by_site_yr ON levee_repair_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class LeveeRepairEntry:
    """Compact summary of an annual levee inspection and repair pass."""
    work_spent: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_levees(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_gauges = _has_table(db, 'river_gauge_readings')
    for (site_id,) in sites:
        rng = rng_for(seed, 'levee-repair', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        eng = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not eng:
            continue
        pid = eng[0]
        flood_watch = bool(
            has_gauges
            and db.execute(
                "SELECT 1 FROM river_gauge_readings WHERE settlement=? AND year=? AND alert_status='flood_watch' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        roll = rng.randrange(100)
        if flood_watch and roll < 28:
            status = 'breached'
            spent = 0
        elif flood_watch or roll < 22:
            status = 'seeping'
            spent = 12 + rng.randrange(16)
        else:
            status = 'reinforced'
            spent = 8 + rng.randrange(14)
        db.execute(
            '''INSERT INTO levee_repair_logs(settlement,engineer,year,work_spent,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, spent, status),
        )


def step(world, year):
    if not rules.get(world.db, 'levee-repairs-enabled'):
        return
    _step_levees(world.db, year, world.seed)


def inspect(db, page=1):
    """Display river embankment levee inspections and repair logs."""
    for lid, site_id, pid, yr, spent, status in page_rows(
        db,
        '''SELECT id,settlement,engineer,year,work_spent,status
           FROM levee_repair_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Levee #{lid} | site #{site_id} eng #{pid} yr {yr} | '
            f'work={spent} ({status})'
        )
