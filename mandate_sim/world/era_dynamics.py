"""Multi-decade spiritual tide cycles and macro world-equilibrium tracker.

Implements Section 070 of the Mandate of Eternity specification:
- Tracks a continuous sinusoidal-style spiritual tide index (0..100) across
  long simulation horizons (`rising`, `crest`, `ebb`, `trough`).
- Adjusts effective equilibrium readings with observed `star_shower_records`
  and `quality_scorecards` without distorting underlying save state.
"""

import math

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE spiritual_tide_cycles(
    year INTEGER PRIMARY KEY,
    base_wave INTEGER NOT NULL CHECK(base_wave BETWEEN 0 AND 100),
    celestial_modifier INTEGER NOT NULL DEFAULT 0,
    effective_tide INTEGER NOT NULL CHECK(effective_tide BETWEEN 0 AND 100),
    phase TEXT NOT NULL CHECK(phase IN ('rising','crest','ebb','trough'))
);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _celestial_modifier(db, year):
    if not _has_table(db, 'star_shower_records'):
        return 0
    row = db.execute(
        '''SELECT count(*),coalesce(sum(CASE WHEN interpreted_as='auspicious' THEN 1 ELSE 0 END),0)
           FROM star_shower_records WHERE year BETWEEN ? AND ?''',
        (max(0, year - 5), year),
    ).fetchone()
    if not row or not row[0]:
        return 0
    return min(12, row[0] * 2 + (row[1] or 0) * 3)


def step_tides(db, year):
    """Record the annual spiritual tide phase across a 120-year macro cycle."""
    angle = (2.0 * math.pi * (year % 120)) / 120.0
    base_wave = int(round(50.0 + 38.0 * math.sin(angle)))
    mod = _celestial_modifier(db, year)
    effective = max(0, min(100, base_wave + mod))
    slope = math.cos(angle)
    if effective >= 75:
        phase = 'crest'
    elif effective <= 25:
        phase = 'trough'
    elif slope >= 0:
        phase = 'rising'
    else:
        phase = 'ebb'
    db.execute(
        '''INSERT INTO spiritual_tide_cycles(year,base_wave,celestial_modifier,effective_tide,phase)
           VALUES(?,?,?,?,?)
           ON CONFLICT(year) DO UPDATE SET
             base_wave=excluded.base_wave,
             celestial_modifier=excluded.celestial_modifier,
             effective_tide=excluded.effective_tide,
             phase=excluded.phase''',
        (year, base_wave, mod, effective, phase),
    )


def step(world, year):
    if not rules.get(world.db, 'era-dynamics-enabled'):
        return
    step_tides(world.db, year)


def inspect(db, page=1):
    for yr, base, mod, eff, phase in page_rows(
        db,
        '''SELECT year,base_wave,celestial_modifier,effective_tide,phase
           FROM spiritual_tide_cycles ORDER BY year DESC''',
        (),
        page,
    ):
        print(f'Year {yr} [{phase}] | tide {eff}% (wave {base}% +{mod})')
