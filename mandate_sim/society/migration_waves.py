"""Stress-driven and opportunity-driven inter-settlement migration logs.

Implements Sections 009, 052, and 073 of the Mandate of Eternity specification:
- Records explicit `migration_records` with origin settlement, destination
  settlement, year, and causal reason (`climate_stress`, `economic_distress`,
  `education`, `opportunity`).
- Preserves prior residence provenance rather than teleporting residents
  silently without causal history.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE migration_records(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    dest_site INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    reason_code TEXT NOT NULL CHECK(reason_code IN ('climate_stress','economic_distress','education','opportunity')),
    CHECK(origin_site<>dest_site)
);
CREATE INDEX mr_by_person ON migration_records(person,year DESC);
CREATE INDEX mr_by_year_reason ON migration_records(year DESC,reason_code);
"""


@dataclass(frozen=True)
class MigrationMove:
    """Compact summary of a logged migration event."""
    origin_site: int
    dest_site: int
    reason: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_migrations(db, year, seed):
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()]
    if len(sites) < 2:
        return
    has_climate = _has_table(db, 'climate_year_states')
    has_hb = _has_table(db, 'household_budgets')
    for site_id in sites:
        rng = rng_for(seed, 'migrate-check', site_id, year)
        stressed = False
        reason = 'opportunity'
        if has_climate:
            crow = db.execute(
                '''SELECT regime FROM climate_year_states
                   WHERE settlement=? AND year=? AND regime IN ('dry','frost')''',
                (site_id, year),
            ).fetchone()
            if crow:
                stressed = True
                reason = 'climate_stress'
        if not stressed and rng.randrange(100) >= 16:
            continue
        mover = db.execute(
            '''SELECT id FROM people WHERE home=? AND death IS NULL AND (?-birth)>=18
               ORDER BY id DESC LIMIT 1''',
            (site_id, year),
        ).fetchone()
        if not mover:
            continue
        pid = mover[0]
        if not stressed and has_hb:
            brow = db.execute(
                'SELECT solvency FROM household_budgets WHERE head_person=?', (pid,)
            ).fetchone()
            if brow and brow[0] == 'distressed':
                reason = 'economic_distress'
        dest_candidates = [s for s in sites if s != site_id]
        dest = dest_candidates[rng.randrange(len(dest_candidates))]
        db.execute(
            '''INSERT INTO migration_records(person,origin_site,dest_site,year,reason_code)
               VALUES(?,?,?,?,?)''',
            (pid, site_id, dest, year, reason),
        )


def step(world, year):
    if not rules.get(world.db, 'migration-waves-enabled'):
        return
    _step_migrations(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recorded inter-settlement migration events and causes."""
    for mid, pid, orig, dest, yr, reason in page_rows(
        db,
        '''SELECT id,person,origin_site,dest_site,year,reason_code
           FROM migration_records ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Migration #{mid} | person #{pid} | site #{orig}->#{dest} | '
            f'yr {yr} | {reason}'
        )
