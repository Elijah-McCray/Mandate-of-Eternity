"""Formation array power integrity and ley-line alignment audits.

Implements Sections 022, 056, and 097 of the Mandate of Eternity specification:
- Logs `formation_audit_logs` recording integer alignment percentage (`0..100`)
  and array standing (`aligned`, `drifting`, `fractured`).
- Responds directly to `formation_calibrations` degraded outcomes and
  `ward_patrol_logs` flickering or breached perimeter wards.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE formation_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    engineer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    alignment_pct INTEGER NOT NULL CHECK(alignment_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('aligned','drifting','fractured'))
);
CREATE INDEX fm_al_by_site_yr ON formation_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class FormationAuditEntry:
    """Compact summary of a formation array alignment audit."""
    alignment_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_formation_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_cal = _has_table(db, 'formation_calibrations')
    has_ward = _has_table(db, 'ward_patrol_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'fm-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        eng = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not eng:
            continue
        pid = eng[0]
        degraded = bool(
            has_cal
            and db.execute(
                "SELECT 1 FROM formation_calibrations WHERE settlement=? AND outcome='degraded' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        ward_bad = bool(
            has_ward
            and db.execute(
                "SELECT 1 FROM ward_patrol_logs WHERE settlement=? AND status IN ('flickering','breached') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if degraded else 0) + (20 if ward_bad else 0)
        align = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if align >= 68:
            status = 'aligned'
        elif align >= 42:
            status = 'drifting'
        else:
            status = 'fractured'
        db.execute(
            '''INSERT INTO formation_audit_logs
               (settlement,engineer,year,alignment_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, align, status),
        )


def step(world, year):
    if not rules.get(world.db, 'formation-audits-enabled'):
        return
    _step_formation_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, align, status in page_rows(
        db,
        '''SELECT id,settlement,engineer,year,alignment_pct,status
           FROM formation_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Formation #{aid} site #{site} engineer #{pid} yr {yr} '
            f'[{status}] | alignment {align}%'
        )
