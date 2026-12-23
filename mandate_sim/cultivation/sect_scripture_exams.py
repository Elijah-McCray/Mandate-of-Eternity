"""Sect scripture comprehension exams and canon mastery progression ledgers.

Implements Sections 016, 046, and 068 of the Mandate of Eternity specification:
- Logs `scripture_exam_logs` tracking disciple comprehension score (`0..100`)
  and exam outcome (`distinction`, `passed`, `retake`).
- Boosts readiness when clean `translation_editions` exist locally.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE scripture_exam_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    disciple INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('distinction','passed','retake'))
);
CREATE INDEX sel_by_site_yr ON scripture_exam_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ScriptureExamEntry:
    """Compact summary of a sect scripture comprehension exam."""
    score: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_scripture_exams(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_trans = _has_table(db, 'translation_editions')
    for (site_id,) in sites:
        rng = rng_for(seed, 'scripture-exam', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        disc = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 12),
        ).fetchone()
        if not disc:
            continue
        pid, comp = disc
        clean = bool(
            has_trans
            and db.execute(
                "SELECT 1 FROM translation_editions WHERE settlement=? AND drift_status='clean' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        score = max(0, min(100, 32 + (comp // 2) + (14 if clean else 0) + rng.randrange(30)))
        if score >= 80:
            outcome = 'distinction'
        elif score >= 52:
            outcome = 'passed'
        else:
            outcome = 'retake'
        db.execute(
            '''INSERT INTO scripture_exam_logs(settlement,disciple,year,score,outcome)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, score, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'scripture-exams-enabled'):
        return
    _step_scripture_exams(world.db, year, world.seed)


def inspect(db, page=1):
    """Display sect scripture comprehension exams."""
    for eid, site_id, pid, yr, score, out in page_rows(
        db,
        '''SELECT id,settlement,disciple,year,score,outcome
           FROM scripture_exam_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ScriptureExam #{eid} | site #{site_id} disciple #{pid} yr {yr} | '
            f'score={score} ({out})'
        )
