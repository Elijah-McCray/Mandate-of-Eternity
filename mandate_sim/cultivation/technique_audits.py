"""Technique field reliability audits tracking meridian backlash and drift.

Implements Sections 015, 047, and 087 of the Mandate of Eternity specification:
- Logs `technique_audit_logs` recording integer reliability index (`0..100`)
  and field rating (`stable`, `unstable`, `hazardous`).
- Responds directly to `meridian_audit_logs` blockages and
  `scripture_exam_logs` distinction comprehension.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE technique_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    examiner INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    reliability_pct INTEGER NOT NULL CHECK(reliability_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('stable','unstable','hazardous'))
);
CREATE INDEX te_al_by_site_yr ON technique_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TechniqueAuditEntry:
    """Compact summary of a technique field reliability audit."""
    reliability_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_technique_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_mer = _has_table(db, 'meridian_audit_logs')
    has_exam = _has_table(db, 'scripture_exam_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'tech-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        exam = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND (people.realm>0 OR EXISTS(SELECT 1 FROM path_practitioners p WHERE p.person=people.id)) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not exam:
            continue
        pid = exam[0]
        blocked = bool(
            has_mer
            and db.execute(
                "SELECT 1 FROM meridian_audit_logs WHERE settlement=? AND status='blocked' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        dist = bool(
            has_exam
            and db.execute(
                "SELECT 1 FROM scripture_exam_logs WHERE settlement=? AND outcome='distinction' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        rel = max(5, min(100, 74 + (14 if dist else 0) - (26 if blocked else 0) + rng.randrange(20) - 10))
        if rel >= 68:
            status = 'stable'
        elif rel >= 42:
            status = 'unstable'
        else:
            status = 'hazardous'
        db.execute(
            '''INSERT INTO technique_audit_logs(settlement,examiner,year,reliability_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, rel, status),
        )


def step(world, year):
    if not rules.get(world.db, 'technique-audits-enabled'):
        return
    _step_technique_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display technique field reliability audits."""
    for tid, site_id, pid, yr, rel, status in page_rows(
        db,
        '''SELECT id,settlement,examiner,year,reliability_pct,status
           FROM technique_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'TechAudit #{tid} | site #{site_id} exam #{pid} yr {yr} | '
            f'rel={rel}% ({status})'
        )
