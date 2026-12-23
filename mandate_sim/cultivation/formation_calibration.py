"""Formation array anchor calibration and harmonic drift maintenance logs.

Implements Sections 022, 056, and 097 of the Mandate of Eternity specification:
- Logs periodic `formation_calibrations` linked to `formation_instances` when
  present.
- Tracks integer `drift_before`, `drift_after`, and maintenance outcomes
  (`tuned`, `drifted`, `degraded`) based on engineer comprehension and local
  weather stress from `climate_year_states`.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE formation_calibrations(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    engineer INTEGER NOT NULL REFERENCES people(id),
    formation_id INTEGER,
    year INTEGER NOT NULL,
    drift_before INTEGER NOT NULL CHECK(drift_before BETWEEN 0 AND 100),
    drift_after INTEGER NOT NULL CHECK(drift_after BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('tuned','drifted','degraded'))
);
CREATE INDEX fc_by_site_yr ON formation_calibrations(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class CalibrationEntry:
    """Compact summary of a formation anchor calibration pass."""
    drift_before: int
    drift_after: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_calibrations(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_forms = _has_table(db, 'formation_instances')
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'formation-cal', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        eng = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not eng:
            continue
        pid, comp = eng
        form_id = None
        if has_forms:
            row = db.execute(
                'SELECT id FROM formation_instances ORDER BY id DESC LIMIT 1',
            ).fetchone()
            if row:
                form_id = row[0]
        weather_stress = 0
        if has_clim and db.execute(
            "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime IN ('monsoon','frost')",
            (site_id, year),
        ).fetchone():
            weather_stress = 14
        before = min(95, 10 + rng.randrange(40) + weather_stress)
        tuning = 12 + min(26, comp // 3) + rng.randrange(14)
        after = max(0, min(100, before - tuning + weather_stress))
        if after <= 15:
            outcome = 'tuned'
        elif after <= before:
            outcome = 'drifted'
        else:
            outcome = 'degraded'
        db.execute(
            '''INSERT INTO formation_calibrations(settlement,engineer,formation_id,year,drift_before,drift_after,outcome)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, pid, form_id, year, before, after, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'formation-calibration-enabled'):
        return
    _step_calibrations(world.db, year, world.seed)


def inspect(db, page=1):
    """Display formation anchor calibration passes and harmonic drift."""
    for cid, site_id, pid, fid, yr, bef, aft, out in page_rows(
        db,
        '''SELECT id,settlement,engineer,formation_id,year,drift_before,drift_after,outcome
           FROM formation_calibrations ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        ref = f'array #{fid}' if fid is not None else 'local ward'
        print(
            f'Calibration #{cid} | site #{site_id} eng #{pid} yr {yr} | '
            f'{ref} drift {bef}->{aft} ({out})'
        )
