"""Local clinic hygiene and triage readiness audits.

Implements Sections 010, 053, and 101 of the Mandate of Eternity specification:
- Logs `clinic_audit_logs` recording integer hygiene percentage (`0..100`) and
  standing (`clean`, `stretched`, `overwhelmed`).
- Responds directly to `clinic_supply_logs` shortages and `well_repair_logs`
  unrestored contamination.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE clinic_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    physician INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    hygiene_pct INTEGER NOT NULL CHECK(hygiene_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('clean','stretched','overwhelmed'))
);
CREATE INDEX clinic_audit_logs_by_site_yr ON clinic_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ClinicAuditEntry:
    """Compact summary of a settlement clinic hygiene audit."""
    hygiene_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_clinic_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_sup = _has_table(db, 'clinic_supply_logs')
    has_well = _has_table(db, 'well_repair_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'clinic-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        phys = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('healer')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not phys:
            continue
        pid = phys[0]
        sup_low = bool(
            has_sup
            and db.execute(
                "SELECT 1 FROM clinic_supply_logs WHERE settlement=? AND status='depleted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        well_bad = bool(
            has_well
            and db.execute(
                "SELECT 1 FROM well_repair_logs WHERE settlement=? AND outcome='unfunded' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (24 if sup_low else 0) + (20 if well_bad else 0)
        hyg = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if hyg >= 68:
            status = 'clean'
        elif hyg >= 42:
            status = 'stretched'
        else:
            status = 'overwhelmed'
        db.execute(
            '''INSERT INTO clinic_audit_logs
               (settlement,physician,year,hygiene_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, hyg, status),
        )


def step(world, year):
    if not rules.get(world.db, 'clinic-audits-enabled'):
        return
    _step_clinic_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, hyg, status in page_rows(
        db,
        '''SELECT id,settlement,physician,year,hygiene_pct,status
           FROM clinic_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Clinic #{aid} site #{site} physician #{pid} yr {yr} '
            f'[{status}] | hygiene {hyg}%'
        )
