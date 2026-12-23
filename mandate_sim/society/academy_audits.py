"""Academy accreditation audits tracking graduation health and funding strain.

Implements Sections 016, 053, and 075 of the Mandate of Eternity specification:
- Logs `academy_audit_logs` recording integer accreditation score (`0..100`)
  and standing (`accredited`, `probation`, `suspended`).
- Responds directly to `school_audit_logs` underfunded flags and
  `scholar_debate_logs` consensus outcomes.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE academy_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    dean INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    score_pct INTEGER NOT NULL CHECK(score_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('accredited','probation','suspended'))
);
CREATE INDEX ac_al_by_site_yr ON academy_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class AcademyAuditEntry:
    """Compact summary of an academy accreditation audit."""
    score_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_academy_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_sch = _has_table(db, 'school_audit_logs')
    has_deb = _has_table(db, 'scholar_debate_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'academy-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        dean = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not dean:
            continue
        pid = dean[0]
        under = bool(
            has_sch
            and db.execute(
                "SELECT 1 FROM school_audit_logs WHERE settlement=? AND status='underfunded' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        cons = bool(
            has_deb
            and db.execute(
                "SELECT 1 FROM scholar_debate_logs WHERE settlement=? AND outcome='consensus' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        score = max(5, min(100, 74 + (14 if cons else 0) - (26 if under else 0) + rng.randrange(20) - 10))
        if score >= 68:
            status = 'accredited'
        elif score >= 44:
            status = 'probation'
        else:
            status = 'suspended'
        db.execute(
            '''INSERT INTO academy_audit_logs(settlement,dean,year,score_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, score, status),
        )


def step(world, year):
    if not rules.get(world.db, 'academy-audits-enabled'):
        return
    _step_academy_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display academy accreditation and standing audits."""
    for aid, site_id, pid, yr, score, status in page_rows(
        db,
        '''SELECT id,settlement,dean,year,score_pct,status
           FROM academy_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'AcademyAudit #{aid} | site #{site_id} dean #{pid} yr {yr} | '
            f'score={score}% ({status})'
        )
