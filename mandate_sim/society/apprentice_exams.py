"""Apprentice guild practical mastery examinations and journeyman promotion.

Implements Sections 016, 053, and 093 of the Mandate of Eternity specification:
- Logs `apprentice_exam_logs` advancing candidates from `mentor_contracts`
  through practical tests (`passed`, `deferred`, `withdrawn`).
- Records integer score (`0..100`) driven by candidate comprehension and local
  mentorship availability.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE apprentice_exam_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    candidate INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('passed','deferred','withdrawn'))
);
CREATE INDEX ael_by_site_yr ON apprentice_exam_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ApprenticeExamEntry:
    """Compact summary of an apprentice practical mastery exam."""
    score: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_exams(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_mentors = _has_table(db, 'mentor_contracts')
    for (site_id,) in sites:
        rng = rng_for(seed, 'apprentice-exam', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        cand = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM mentor_contracts c WHERE c.apprentice=people.id AND c.settlement=people.home AND c.status='active') ORDER BY id DESC LIMIT 1""",
            (site_id, year - 12),
        ).fetchone()
        if not cand:
            continue
        pid, comp = cand
        mentored = bool(
            has_mentors
            and db.execute('SELECT 1 FROM mentor_contracts LIMIT 1').fetchone()
        )
        score = max(0, min(100, 34 + (comp // 2) + (12 if mentored else 0) + rng.randrange(30)))
        if score >= 62:
            outcome = 'passed'
        elif score >= 36:
            outcome = 'deferred'
        else:
            outcome = 'withdrawn'
        db.execute(
            '''INSERT INTO apprentice_exam_logs(settlement,candidate,year,score,outcome)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, score, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'apprentice-exams-enabled'):
        return
    _step_exams(world.db, year, world.seed)


def inspect(db, page=1):
    """Display apprentice guild practical mastery exams."""
    for eid, site_id, pid, yr, score, out in page_rows(
        db,
        '''SELECT id,settlement,candidate,year,score,outcome
           FROM apprentice_exam_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ApprenticeExam #{eid} | site #{site_id} cand #{pid} yr {yr} | '
            f'score={score} ({out})'
        )
