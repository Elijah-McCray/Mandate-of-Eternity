"""Ruin expedition dispatches, site survey yields, and weather turnbacks.

Implements Sections 024, 057, and 079 of the Mandate of Eternity specification:
- Logs `ruin_expeditions` linked to `ruin_strata` when present.
- Resolves dispatch outcomes (`artifact_found`, `survey_logged`, `turned_back`)
  responding to real `climate_year_states` hazards and leader comprehension.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ruin_expeditions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    leader INTEGER NOT NULL REFERENCES people(id),
    stratum_id INTEGER,
    year INTEGER NOT NULL,
    crew_size INTEGER NOT NULL CHECK(crew_size>=1),
    relic_units INTEGER NOT NULL CHECK(relic_units>=0),
    outcome TEXT NOT NULL CHECK(outcome IN ('artifact_found','survey_logged','turned_back'))
);
CREATE INDEX ruin_expeditions_by_site_yr ON ruin_expeditions(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ExpeditionSummary:
    """Compact summary of a ruin expedition dispatch."""
    crew_size: int
    relic_units: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_expeditions(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_strata = _has_table(db, 'ruin_strata')
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'ruin-exp', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        leader = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not leader:
            continue
        pid, comp = leader
        stratum_id = None
        if has_strata:
            row = db.execute(
                'SELECT id FROM ruin_strata ORDER BY id DESC LIMIT 1',
            ).fetchone()
            if row:
                stratum_id = row[0]
        weather_bad = False
        if has_clim and db.execute(
            "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime IN ('monsoon','frost')",
            (site_id, year),
        ).fetchone():
            weather_bad = True
        crew = 3 + rng.randrange(6)
        roll = rng.randrange(100) + min(15, comp // 6) - (24 if weather_bad else 0)
        if roll >= 65:
            outcome = 'artifact_found'
            relics = 1 + rng.randrange(3)
        elif roll >= 30:
            outcome = 'survey_logged'
            relics = 0
        else:
            outcome = 'turned_back'
            relics = 0
        db.execute(
            '''INSERT INTO ruin_expeditions(settlement,leader,stratum_id,year,crew_size,relic_units,outcome)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, pid, stratum_id, year, crew, relics, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'ruin-expeditions-enabled'):
        return
    _step_expeditions(world.db, year, world.seed)


def inspect(db, page=1):
    """Display ruin expedition dispatches and recovered relic counts."""
    for eid, site_id, pid, sid, yr, crew, relics, out in page_rows(
        db,
        '''SELECT id,settlement,leader,stratum_id,year,crew_size,relic_units,outcome
           FROM ruin_expeditions ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        ref = f'stratum #{sid}' if sid is not None else 'uncharted ruin'
        print(
            f'Expedition #{eid} | site #{site_id} leader #{pid} yr {yr} | '
            f'{ref} crew={crew} relics={relics} ({out})'
        )
