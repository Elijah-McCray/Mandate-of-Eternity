"""Academy and clan school attendance, curriculum, and funding audits.

Implements Sections 016, 053, and 075 of the Mandate of Eternity specification:
- Logs `school_audit_logs` tracking enrolled cohort count and institutional
  standing (`thriving`, `strained`, `underfunded`).
- Links standing directly to `apprentice_exam_logs` pass outcomes when present.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE school_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    inspector INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    cohort_size INTEGER NOT NULL CHECK(cohort_size>=0),
    status TEXT NOT NULL CHECK(status IN ('thriving','strained','underfunded'))
);
CREATE INDEX sc_al_by_site_yr ON school_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SchoolAuditEntry:
    """Compact summary of a school attendance and funding audit."""
    cohort_size: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_school_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_exams = _has_table(db, 'apprentice_exam_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'school-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        insp = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not insp:
            continue
        pid = insp[0]
        passed = bool(
            has_exams
            and db.execute(
                "SELECT 1 FROM apprentice_exam_logs WHERE settlement=? AND outcome='passed' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        cohort = 6 + rng.randrange(20) + (6 if passed else 0)
        roll = rng.randrange(100)
        if passed or roll >= 48:
            status = 'thriving'
        elif roll >= 20:
            status = 'strained'
        else:
            status = 'underfunded'
        db.execute(
            '''INSERT INTO school_audit_logs(settlement,inspector,year,cohort_size,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, cohort, status),
        )


def step(world, year):
    if not rules.get(world.db, 'school-audits-enabled'):
        return
    _step_school_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display academy and school funding audits."""
    for sid, site_id, pid, yr, cohort, status in page_rows(
        db,
        '''SELECT id,settlement,inspector,year,cohort_size,status
           FROM school_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SchoolAudit #{sid} | site #{site_id} insp #{pid} yr {yr} | '
            f'cohort={cohort} ({status})'
        )
