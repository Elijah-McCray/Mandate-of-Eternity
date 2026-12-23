"""Canal dredging, silt clearance maintenance, and monsoon silting logs.

Implements Sections 026, 052, and 076 of the Mandate of Eternity specification:
- Logs `canal_dredging_logs` tracking waterway silt depth cleared, integer
  maintenance spend, and operational status (`cleared`, `silted`,
  `deferred_funds`).
- Responds directly to same-year `climate_year_states` monsoon runoff that
  increases silting risk.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE canal_dredging_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    overseer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    silt_cleared INTEGER NOT NULL CHECK(silt_cleared>=0),
    cost_spent INTEGER NOT NULL CHECK(cost_spent>=0),
    status TEXT NOT NULL CHECK(status IN ('cleared','silted','deferred_funds'))
);
CREATE INDEX cdl_by_site_yr ON canal_dredging_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class DredgeSummary:
    """Compact summary of an annual canal dredging pass."""
    silt_cleared: int
    cost_spent: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_dredging(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'canal-dredge', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        overseer = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not overseer:
            continue
        pid = overseer[0]
        monsoon = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='monsoon'",
                (site_id, year),
            ).fetchone()
        )
        roll = rng.randrange(100)
        if monsoon and roll < 42:
            status = 'silted'
            silt = 2 + rng.randrange(6)
            cost = 8 + rng.randrange(10)
        elif roll < 80:
            status = 'cleared'
            silt = 8 + rng.randrange(18) + (6 if monsoon else 0)
            cost = 10 + rng.randrange(16)
        else:
            status = 'deferred_funds'
            silt = 0
            cost = 0
        db.execute(
            '''INSERT INTO canal_dredging_logs(settlement,overseer,year,silt_cleared,cost_spent,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, silt, cost, status),
        )


def step(world, year):
    if not rules.get(world.db, 'canal-dredging-enabled'):
        return
    _step_dredging(world.db, year, world.seed)


def inspect(db, page=1):
    """Display canal dredging passes, silt clearance, and maintenance spend."""
    for did, site_id, pid, yr, silt, cost, status in page_rows(
        db,
        '''SELECT id,settlement,overseer,year,silt_cleared,cost_spent,status
           FROM canal_dredging_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Dredge #{did} | site #{site_id} overseer #{pid} yr {yr} | '
            f'silt={silt} coin={cost} ({status})'
        )
