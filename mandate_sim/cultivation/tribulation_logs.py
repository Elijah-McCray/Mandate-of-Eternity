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
    target_realm INTEGER NOT NULL CHECK(target_realm BETWEEN 3 AND 10),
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


def install_source_link(db):
    if 'attempt' not in {row[1] for row in db.execute('PRAGMA table_info(tribulation_records)')}:
        db.execute('ALTER TABLE tribulation_records ADD COLUMN attempt INTEGER REFERENCES breakthrough_attempts(id)')
    db.execute('CREATE UNIQUE INDEX IF NOT EXISTS tr_source_attempt ON tribulation_records(attempt) WHERE attempt IS NOT NULL')


def _step_tribulations(db, year, seed):
    """Project completed canonical trials; do not invent a parallel outcome."""
    db.execute("""INSERT INTO tribulation_records(person,settlement,year,target_realm,waves,
        intensity,readiness_snapshot,outcome,attempt)
        SELECT a.person,w.site,a.year,a.target,min(9,max(1,a.target-1)),
               max(10,min(100,j.severity)),max(0,min(100,j.personal)),
               CASE WHEN a.outcome='setback' THEN 'failed_retreated'
                    WHEN j.grade='flawed' THEN 'passed_scarred' ELSE 'passed' END,a.id
        FROM breakthrough_attempts a JOIN trial_judgments j ON j.attempt=a.id
        JOIN work_orders w ON w.id=j.work
        WHERE a.year<=? AND a.target BETWEEN 3 AND 10
          AND NOT EXISTS(SELECT 1 FROM tribulation_records r WHERE r.attempt=a.id)
        ORDER BY a.id""", (year,))


def step(world, year):
    if not rules.get(world.db, 'tribulation-logs-enabled'):
        return
    _step_tribulations(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recorded high-realm breakthrough tribulation trials."""
    for tid, pid, site_id, yr, tr, waves, inten, ready, outcome, attempt in page_rows(
        db,
        '''SELECT id,person,settlement,year,target_realm,waves,intensity,readiness_snapshot,outcome,attempt
           FROM tribulation_records ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Tribulation #{tid} | person #{pid} (site #{site_id}) yr {yr} | '
            f'R{tr} ({waves}w, int {inten}) | ready {ready} | {outcome} | ' + (f'attempt #{attempt}' if attempt else 'legacy unlinked record')
        )
