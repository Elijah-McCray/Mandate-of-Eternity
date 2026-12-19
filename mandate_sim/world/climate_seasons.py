"""Deterministic annual climate indicators, rainfall indices, and harvest modifiers.

Implements Sections 008, 052, and 070 of the Mandate of Eternity specification:
- Records per-settlement annual climate states (`climate_year_states`) with
  explicit rainfall index, temperature delta, harvest modifier (basis points),
  and weather regime (`abundant`, `normal`, `dry`, `frost`, `monsoon`).
- Provides read-only context for agriculture, travel, and ecology systems
  without mutating historical weather records.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE climate_year_states(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    rainfall_idx INTEGER NOT NULL CHECK(rainfall_idx BETWEEN 0 AND 100),
    temp_delta_c INTEGER NOT NULL CHECK(temp_delta_c BETWEEN -8 AND 8),
    harvest_mod_bps INTEGER NOT NULL CHECK(harvest_mod_bps BETWEEN 5000 AND 14000),
    regime TEXT NOT NULL CHECK(regime IN ('abundant','normal','dry','frost','monsoon')),
    UNIQUE(settlement,year)
);
CREATE INDEX cys_by_year_regime ON climate_year_states(year DESC,regime);
"""


@dataclass(frozen=True)
class ClimateSummary:
    """Compact seasonal climate modifier for a settlement year."""
    regime: str
    harvest_mod_bps: int


def _classify(rain, temp):
    if temp <= -4:
        return 'frost', 7600
    if rain >= 82:
        return 'monsoon', 9200
    if rain <= 26:
        return 'dry', 6800
    if rain >= 58 and -1 <= temp <= 2:
        return 'abundant', 12000
    return 'normal', 10000


def _step_climate(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 24').fetchall()
    for (site_id,) in sites:
        rng = rng_for(seed, 'climate-yr', site_id, year)
        rain = 15 + rng.randrange(76)
        temp = rng.randrange(13) - 6
        regime, mod_bps = _classify(rain, temp)
        db.execute(
            '''INSERT OR IGNORE INTO climate_year_states
               (settlement,year,rainfall_idx,temp_delta_c,harvest_mod_bps,regime)
               VALUES(?,?,?,?,?,?)''',
            (site_id, year, rain, temp, mod_bps, regime),
        )


def step(world, year):
    if not rules.get(world.db, 'climate-seasons-enabled'):
        return
    _step_climate(world.db, year, world.seed)


def inspect(db, page=1):
    """Display annual per-settlement climate regimes and harvest modifiers."""
    for cid, site_id, yr, rain, temp, mod_bps, regime in page_rows(
        db,
        '''SELECT id,settlement,year,rainfall_idx,temp_delta_c,harvest_mod_bps,regime
           FROM climate_year_states ORDER BY year DESC,settlement''',
        (),
        page,
    ):
        print(
            f'Climate #{cid} | site #{site_id} yr {yr} | {regime} | '
            f'rain {rain}/100 temp {temp:+d}C | harvest {mod_bps/100:.0f}%'
        )
