"""Settlement water wells, drought depletion, pollution risk, and potable status.

Implements Sections 008, 020, and 076 of the Mandate of Eternity specification:
- Models municipal `water_wells` tracking water level (`0..100`) and
  contamination (`0..100`) per settlement.
- Responds directly to `climate_year_states` (`dry`/`monsoon`) and
  `ecological_pollution_sites.pollution_load`, feeding `failure_propagation.py`
  (`'WATER_SHORTAGE'`) when a settlement's well runs dry or unsafe.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE water_wells(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    water_level_pct INTEGER NOT NULL CHECK(water_level_pct BETWEEN 0 AND 100),
    contamination_pct INTEGER NOT NULL CHECK(contamination_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('potable','low','contaminated','dry')),
    updated_year INTEGER NOT NULL
);
CREATE INDEX ww_by_status ON water_wells(status,water_level_pct);
"""


@dataclass(frozen=True)
class WellStatus:
    """Compact potable water status snapshot for a settlement."""
    water_level: int
    contamination: int
    status: str


def _status_for(level, contam):
    if level <= 10:
        return 'dry'
    if contam >= 55:
        return 'contaminated'
    if level <= 35:
        return 'low'
    return 'potable'


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_wells(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_poll = _has_table(db, 'ecological_pollution_sites')
    for (site_id,) in sites:
        row = db.execute(
            'SELECT water_level_pct,contamination_pct FROM water_wells WHERE settlement=?',
            (site_id,),
        ).fetchone()
        level, contam = row if row else (82, 5)
        delta_l = 0
        if has_clim:
            crow = db.execute(
                'SELECT regime FROM climate_year_states WHERE settlement=? AND year=?',
                (site_id, year),
            ).fetchone()
            if crow:
                if crow[0] == 'dry':
                    delta_l = -14
                elif crow[0] == 'monsoon':
                    delta_l = 12
                elif crow[0] == 'abundant':
                    delta_l = 6
        rng = rng_for(seed, 'well-step', site_id, year)
        new_level = max(0, min(100, level + delta_l + (rng.randrange(5) - 2)))
        target_contam = 4
        if has_poll:
            prow = db.execute(
                'SELECT pollution_load FROM ecological_pollution_sites WHERE settlement=?',
                (site_id,),
            ).fetchone()
            if prow:
                target_contam = min(90, prow[0] // 2 + 4)
        if contam < target_contam:
            new_contam = min(100, contam + 4)
        else:
            new_contam = max(0, contam - 3)
        status = _status_for(new_level, new_contam)
        db.execute(
            '''INSERT INTO water_wells(settlement,water_level_pct,contamination_pct,status,updated_year)
               VALUES(?,?,?,?,?)
               ON CONFLICT(settlement) DO UPDATE SET
                 water_level_pct=excluded.water_level_pct,
                 contamination_pct=excluded.contamination_pct,
                 status=excluded.status,
                 updated_year=excluded.updated_year''',
            (site_id, new_level, new_contam, status, year),
        )


def step(world, year):
    if not rules.get(world.db, 'water-wells-enabled'):
        return
    _step_wells(world.db, year, world.seed)


def inspect(db, page=1):
    """Display settlement potable water levels and contamination status."""
    for site_id, level, contam, status, yr in page_rows(
        db,
        '''SELECT settlement,water_level_pct,contamination_pct,status,updated_year
           FROM water_wells ORDER BY status IN ('dry','contaminated') DESC,settlement''',
        (),
        page,
    ):
        print(
            f'Well site #{site_id} | level {level}% | contam {contam}% | '
            f'{status} (yr {yr})'
        )
