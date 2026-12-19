"""Climate- and pollution-responsive annual agricultural harvest ledgers.

Implements Sections 020, 054, and 099 of the Mandate of Eternity specification:
- Records explicit annual yields (`harvest_records`) by settlement and crop
  (`grain`, `silverleaf`, `red_reed`, `cloud_moss`).
- Scales baseline yield directly by `climate_year_states.harvest_mod_bps` and
  `ecological_pollution_sites.pollution_load` so weather shocks and contamination
  visibly reduce real agricultural output.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE harvest_records(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    crop_kind TEXT NOT NULL CHECK(crop_kind IN ('grain','silverleaf','red_reed','cloud_moss')),
    base_yield INTEGER NOT NULL CHECK(base_yield>0),
    climate_mod_bps INTEGER NOT NULL CHECK(climate_mod_bps BETWEEN 5000 AND 14000),
    pollution_penalty_pct INTEGER NOT NULL CHECK(pollution_penalty_pct BETWEEN 0 AND 40),
    actual_yield INTEGER NOT NULL CHECK(actual_yield>=0),
    UNIQUE(settlement,year,crop_kind)
);
CREATE INDEX hr_by_site_yr ON harvest_records(settlement,year DESC,crop_kind);
"""

CROPS = (
    ('grain', 100),
    ('silverleaf', 30),
    ('red_reed', 26),
    ('cloud_moss', 20),
)


@dataclass(frozen=True)
class HarvestResult:
    """Compact outcome of computing an annual crop harvest."""
    actual_yield: int
    climate_bps: int
    pollution_pct: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_harvests(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_poll = _has_table(db, 'ecological_pollution_sites')
    for (site_id,) in sites:
        clim_bps = 10000
        if has_clim:
            crow = db.execute(
                'SELECT harvest_mod_bps FROM climate_year_states WHERE settlement=? AND year=?',
                (site_id, year),
            ).fetchone()
            if crow:
                clim_bps = crow[0]
        poll_pen = 0
        if has_poll:
            prow = db.execute(
                'SELECT pollution_load FROM ecological_pollution_sites WHERE settlement=?',
                (site_id,),
            ).fetchone()
            if prow and prow[0] >= 20:
                poll_pen = min(40, (prow[0] - 10) // 2)
        for crop, base_q in CROPS:
            rng = rng_for(seed, 'harvest-yr', site_id, crop, year)
            base_var = max(1, base_q + rng.randrange(15) - 7)
            after_clim = (base_var * clim_bps) // 10000
            actual = max(0, (after_clim * (100 - poll_pen)) // 100)
            db.execute(
                '''INSERT OR IGNORE INTO harvest_records
                   (settlement,year,crop_kind,base_yield,climate_mod_bps,pollution_penalty_pct,actual_yield)
                   VALUES(?,?,?,?,?,?,?)''',
                (site_id, year, crop, base_var, clim_bps, poll_pen, actual),
            )


def step(world, year):
    if not rules.get(world.db, 'harvest-ledgers-enabled'):
        return
    _step_harvests(world.db, year, world.seed)


def inspect(db, page=1):
    """Display annual settlement agricultural harvests with modifiers."""
    for hid, site_id, yr, crop, base_q, clim_bps, poll_pen, actual in page_rows(
        db,
        '''SELECT id,settlement,year,crop_kind,base_yield,climate_mod_bps,pollution_penalty_pct,actual_yield
           FROM harvest_records ORDER BY year DESC,settlement,crop_kind''',
        (),
        page,
    ):
        print(
            f'Harvest #{hid} | site #{site_id} yr {yr} | {crop:10s} | '
            f'{actual}/{base_q} (clim {clim_bps/100:.0f}%, poll -{poll_pen}%)'
        )
