"""Salt evaporation works, monopoly duty ledgers, and weather yield tracking.

Implements Sections 020, 027, and 058 of the Mandate of Eternity specification:
- Logs `salt_batches` recording harvested salt units, integer monopoly duty
  withheld, and quality grade (`refined`, `table`, `coarse`).
- Boosts evaporation yield during dry `climate_year_states` regimes and
  degrades grade/output during monsoons.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE salt_batches(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    producer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    units_made INTEGER NOT NULL CHECK(units_made>=1),
    duty_paid INTEGER NOT NULL CHECK(duty_paid>=0),
    quality_grade TEXT NOT NULL CHECK(quality_grade IN ('refined','table','coarse'))
);
CREATE INDEX sb_by_site_yr ON salt_batches(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SaltBatchEntry:
    """Compact summary of an annual salt evaporation batch."""
    units_made: int
    duty_paid: int
    quality_grade: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_salt(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'salt-batch', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        maker = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('miner','artisan')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not maker:
            continue
        pid, comp = maker
        regime = 'normal'
        if has_clim:
            row = db.execute(
                'SELECT regime FROM climate_year_states WHERE settlement=? AND year=?',
                (site_id, year),
            ).fetchone()
            if row:
                regime = row[0]
        if regime == 'monsoon':
            units = 4 + rng.randrange(8)
            grade = 'coarse'
        elif regime == 'drought':
            units = 14 + rng.randrange(16)
            grade = 'refined' if comp >= 50 or rng.randrange(100) < 40 else 'table'
        else:
            units = 8 + rng.randrange(14)
            grade = 'refined' if comp >= 65 else 'table'
        duty = max(1, units // 4)
        db.execute(
            '''INSERT INTO salt_batches(settlement,producer,year,units_made,duty_paid,quality_grade)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, units, duty, grade),
        )


def step(world, year):
    if not rules.get(world.db, 'salt-works-enabled'):
        return
    _step_salt(world.db, year, world.seed)


def inspect(db, page=1):
    """Display salt evaporation batches, monopoly duties, and grades."""
    for sid, site_id, pid, yr, units, duty, grade in page_rows(
        db,
        '''SELECT id,settlement,producer,year,units_made,duty_paid,quality_grade
           FROM salt_batches ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Salt #{sid} | site #{site_id} maker #{pid} yr {yr} | '
            f'{units}x {grade} (duty {duty})'
        )
