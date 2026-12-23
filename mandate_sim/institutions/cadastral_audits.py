"""Cadastral land-registry accuracy and parcel-title audits.

Implements Sections 026, 059, and 076 of the Mandate of Eternity specification:
- Logs `cadastral_audit_logs` recording integer accuracy percentage (`0..100`)
  and registry standing (`reconciled`, `drifting`, `disputed`).
- Responds directly to `census_audit_logs` reporting discrepancies and
  `boundary_inspections` disputed boundary markers.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE cadastral_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    surveyor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    accuracy_pct INTEGER NOT NULL CHECK(accuracy_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('reconciled','drifting','disputed'))
);
CREATE INDEX cd_al_by_site_yr ON cadastral_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class CadastralAuditEntry:
    """Compact summary of a cadastral land-registry audit."""
    accuracy_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_cadastral_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_cen = _has_table(db, 'census_audit_logs')
    has_bnd = _has_table(db, 'boundary_inspections')
    for (site_id,) in sites:
        rng = rng_for(seed, 'cad-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        surv = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not surv:
            continue
        pid = surv[0]
        cen_off = bool(
            has_cen
            and db.execute(
                'SELECT 1 FROM census_audit_logs WHERE settlement=? AND actual_count<>reported_count AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        bnd_disp = bool(
            has_bnd
            and db.execute(
                "SELECT 1 FROM boundary_inspections WHERE settlement=? AND status='disputed' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if cen_off else 0) + (20 if bnd_disp else 0)
        acc = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if acc >= 68:
            status = 'reconciled'
        elif acc >= 42:
            status = 'drifting'
        else:
            status = 'disputed'
        db.execute(
            '''INSERT INTO cadastral_audit_logs
               (settlement,surveyor,year,accuracy_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, acc, status),
        )


def step(world, year):
    if not rules.get(world.db, 'cadastral-audits-enabled'):
        return
    _step_cadastral_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, acc, status in page_rows(
        db,
        '''SELECT id,settlement,surveyor,year,accuracy_pct,status
           FROM cadastral_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Cadastral #{aid} site #{site} surveyor #{pid} yr {yr} '
            f'[{status}] | accuracy {acc}%'
        )
