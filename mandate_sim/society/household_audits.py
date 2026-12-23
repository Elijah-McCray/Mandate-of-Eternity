"""Household solvency, food security, and care resilience audits.

Implements Sections 010, 053, and 073 of the Mandate of Eternity specification:
- Logs `household_audit_logs` recording integer resilience percentage (`0..100`)
  and household standing (`stable`, `strained`, `distressed`).
- Responds directly to `granary_supply_logs` critical reserves and
  `clinic_audit_logs` overwhelmed hygiene status.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE household_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    steward INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    resilience_pct INTEGER NOT NULL CHECK(resilience_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('stable','strained','distressed'))
);
CREATE INDEX hh_al_by_site_yr ON household_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class HouseholdAuditEntry:
    """Compact summary of a household resilience audit."""
    resilience_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_household_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_gran = _has_table(db, 'granary_supply_logs')
    has_clin = _has_table(db, 'clinic_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'hh-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        steward = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not steward:
            continue
        pid = steward[0]
        gran_bad = bool(
            has_gran
            and db.execute(
                "SELECT 1 FROM granary_supply_logs WHERE settlement=? AND status='critical' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        clin_bad = bool(
            has_clin
            and db.execute(
                "SELECT 1 FROM clinic_audit_logs WHERE settlement=? AND status='overwhelmed' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (24 if gran_bad else 0) + (20 if clin_bad else 0)
        res = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if res >= 68:
            status = 'stable'
        elif res >= 42:
            status = 'strained'
        else:
            status = 'distressed'
        db.execute(
            '''INSERT INTO household_audit_logs
               (settlement,steward,year,resilience_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, res, status),
        )


def step(world, year):
    if not rules.get(world.db, 'household-audits-enabled'):
        return
    _step_household_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, res, status in page_rows(
        db,
        '''SELECT id,settlement,steward,year,resilience_pct,status
           FROM household_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'HouseholdAudit #{aid} site #{site} steward #{pid} yr {yr} '
            f'[{status}] | resilience {res}%'
        )
