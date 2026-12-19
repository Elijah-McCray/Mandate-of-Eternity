"""High-realm breakthrough tribulation trial records and lasting outcome ledgers.

Implements Sections 013, 045, and 091 of the Mandate of Eternity specification:
- Records explicit `tribulation_records` for high-realm cultivators attempting
  major transitions, capturing wave count, intensity, preparedness snapshot, and
  durable outcomes (`passed`, `passed_scarred`, `failed_retreated`).
- Reads `meridian_strain_records` when available so unhealed strain directly
  increases tribulation scarring risk.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tribulation_records(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    target_realm INTEGER NOT NULL CHECK(target_realm BETWEEN 3 AND 9),
    waves INTEGER NOT NULL CHECK(waves BETWEEN 1 AND 9),
    intensity INTEGER NOT NULL CHECK(intensity BETWEEN 10 AND 100),
    readiness_snapshot INTEGER NOT NULL CHECK(readiness_snapshot BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('passed','passed_scarred','failed_retreated'))
);
CREATE INDEX tr_by_person_yr ON tribulation_records(person,year DESC,id DESC);
CREATE INDEX tr_by_outcome ON tribulation_records(outcome,target_realm);
"""


@dataclass(frozen=True)
class TribulationResult:
    """Compact outcome of a recorded high-realm tribulation trial."""
    outcome: str
    waves: int
    intensity: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_tribulations(db, year, seed):
    candidates = db.execute(
        '''SELECT id,home,realm,comprehension FROM people
           WHERE death IS NULL AND realm BETWEEN 3 AND 8
           ORDER BY realm DESC,id LIMIT 12'''
    ).fetchall()
    has_strain = _has_table(db, 'meridian_strain_records')
    for pid, site_id, realm, comp in candidates:
        rng = rng_for(seed, 'tribulation-trial', pid, year)
        if rng.randrange(100) >= 12:
            continue
        strain_pen = 0
        if has_strain:
            srow = db.execute(
                'SELECT strain_load FROM meridian_strain_records WHERE person=?', (pid,)
            ).fetchone()
            if srow:
                strain_pen = srow[0] // 3
        target = min(9, realm + 1)
        waves = max(1, min(9, target - 1))
        intensity = max(10, min(100, 22 + target * 9 + rng.randrange(16)))
        readiness = max(0, min(100, 35 + (comp // 2) + rng.randrange(25) - strain_pen))
        margin = readiness - (intensity // 2)
        if margin >= 18:
            outcome = 'passed'
        elif margin >= 0:
            outcome = 'passed_scarred'
        else:
            outcome = 'failed_retreated'
        db.execute(
            '''INSERT INTO tribulation_records
               (person,settlement,year,target_realm,waves,intensity,readiness_snapshot,outcome)
               VALUES(?,?,?,?,?,?,?,?)''',
            (pid, site_id, year, target, waves, intensity, readiness, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'tribulation-logs-enabled'):
        return
    _step_tribulations(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recorded high-realm breakthrough tribulation trials."""
    for tid, pid, site_id, yr, tr, waves, inten, ready, outcome in page_rows(
        db,
        '''SELECT id,person,settlement,year,target_realm,waves,intensity,readiness_snapshot,outcome
           FROM tribulation_records ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Tribulation #{tid} | person #{pid} (site #{site_id}) yr {yr} | '
            f'R{tr} ({waves}w, int {inten}) | ready {ready} | {outcome}'
        )
