"""Settlement drought water/grain rationing decrees and allocation compliance.

Implements Sections 020, 052, and 076 of the Mandate of Eternity specification:
- Logs `drought_ration_logs` activated when `climate_year_states` shows
  drought or `water_wells` report dry/contaminated states.
- Tracks integer allocation percentage (`10..100`) and status (`active`,
  `eased`, `exhausted`).
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE drought_ration_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    magistrate INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    allocation_pct INTEGER NOT NULL CHECK(allocation_pct BETWEEN 10 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','eased','exhausted'))
);
CREATE INDEX drl_by_site_yr ON drought_ration_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class RationSummary:
    """Compact summary of a settlement drought rationing decree."""
    allocation_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_rations(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_well = _has_table(db, 'water_wells')
    for (site_id,) in sites:
        rng = rng_for(seed, 'drought-ration', site_id, year)
        drought = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='drought'",
                (site_id, year),
            ).fetchone()
        )
        well_bad = bool(
            has_well
            and db.execute(
                "SELECT 1 FROM water_wells WHERE settlement=? AND status IN ('dry','contaminated')",
                (site_id,),
            ).fetchone()
        )
        if not (drought or well_bad) and rng.randrange(100) >= 12:
            continue
        mag = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not mag:
            continue
        pid = mag[0]
        if drought and well_bad:
            alloc = 25 + rng.randrange(25)
            status = 'exhausted' if alloc < 35 else 'active'
        elif drought or well_bad:
            alloc = 45 + rng.randrange(30)
            status = 'active'
        else:
            alloc = 80 + rng.randrange(21)
            status = 'eased'
        db.execute(
            '''INSERT INTO drought_ration_logs(settlement,magistrate,year,allocation_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, alloc, status),
        )


def step(world, year):
    if not rules.get(world.db, 'drought-rationing-enabled'):
        return
    _step_rations(world.db, year, world.seed)


def inspect(db, page=1):
    """Display settlement drought rationing decrees and allocation levels."""
    for rid, site_id, pid, yr, alloc, status in page_rows(
        db,
        '''SELECT id,settlement,magistrate,year,allocation_pct,status
           FROM drought_ration_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Ration #{rid} | site #{site_id} mag #{pid} yr {yr} | '
            f'alloc={alloc}% ({status})'
        )
