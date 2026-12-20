"""Tuition-backed academy enrollments, curriculum tracks, and graduation outcomes.

Implements Sections 016, 053, and 073 of the Mandate of Eternity specification:
- Records explicit `academy_enrollments` with tuition debited from
  `household_budgets.savings` when available rather than free universal schooling.
- Tracks curriculum tracks (`literacy`, `stewardship`, `alchemy_basics`,
  `formation_theory`, `martial_drill`) through graduation or withdrawal.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE academy_enrollments(
    id INTEGER PRIMARY KEY,
    student INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    track TEXT NOT NULL CHECK(track IN ('literacy','stewardship','alchemy_basics','formation_theory','martial_drill')),
    enrolled_year INTEGER NOT NULL,
    tuition_paid INTEGER NOT NULL DEFAULT 0 CHECK(tuition_paid>=0),
    years_completed INTEGER NOT NULL DEFAULT 0 CHECK(years_completed>=0),
    status TEXT NOT NULL CHECK(status IN ('enrolled','graduated','withdrawn'))
);
CREATE UNIQUE INDEX one_active_academy_enrollment
    ON academy_enrollments(student) WHERE status='enrolled';
CREATE INDEX ae_by_site_status ON academy_enrollments(settlement,status);
"""

TRACKS = ('literacy', 'stewardship', 'alchemy_basics', 'formation_theory', 'martial_drill')


@dataclass(frozen=True)
class EnrollmentStep:
    """Compact summary of annual academy progression."""
    graduated: int
    withdrawn: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _advance_enrollments(db, year):
    rows = db.execute(
        '''SELECT ae.id,ae.student,ae.years_completed,p.death
           FROM academy_enrollments ae
           JOIN people p ON p.id=ae.student
           WHERE ae.status='enrolled'
           ORDER BY ae.id LIMIT 32'''
    ).fetchall()
    graduated = 0
    withdrawn = 0
    for eid, sid, yrs, death in rows:
        if death is not None:
            db.execute("UPDATE academy_enrollments SET status='withdrawn' WHERE id=?", (eid,))
            withdrawn += 1
            continue
        new_yrs = yrs + 1
        if new_yrs >= 3:
            db.execute(
                "UPDATE academy_enrollments SET years_completed=?,status='graduated' WHERE id=?",
                (new_yrs, eid),
            )
            graduated += 1
        else:
            db.execute(
                'UPDATE academy_enrollments SET years_completed=? WHERE id=?',
                (new_yrs, eid),
            )
    return EnrollmentStep(graduated, withdrawn)


def _enroll_students(db, year, seed):
    candidates = db.execute(
        '''SELECT p.id,p.home FROM people p
           WHERE p.death IS NULL AND (?-p.birth) BETWEEN 8 AND 24
             AND NOT EXISTS (
                 SELECT 1 FROM academy_enrollments ae WHERE ae.student=p.id AND ae.status='enrolled'
             )
           ORDER BY p.birth DESC,p.id LIMIT 16''',
        (year,),
    ).fetchall()
    has_hb = _has_table(db, 'household_budgets')
    has_se = _has_table(db, 'settlement_economy')
    for pid, site_id in candidates:
        rng = rng_for(seed, 'academy-enroll', pid, year)
        if rng.randrange(100) >= 28:
            continue
        tuition = 2
        paid = 0
        if has_hb:
            if db.execute(
                'UPDATE household_budgets SET savings=savings-? WHERE head_person=? AND savings>=?',
                (tuition, pid, tuition),
            ).rowcount:
                paid = tuition
                if has_se:
                    db.execute(
                        'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                        (tuition, site_id),
                    )
        track = TRACKS[rng.randrange(len(TRACKS))]
        db.execute(
            '''INSERT OR IGNORE INTO academy_enrollments
               (student,settlement,track,enrolled_year,tuition_paid,years_completed,status)
               VALUES(?,?,?,?,?,0,'enrolled')''',
            (pid, site_id, track, year, paid),
        )


def step(world, year):
    if not rules.get(world.db, 'academy-enrollments-enabled'):
        return
    _advance_enrollments(world.db, year)
    _enroll_students(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active, graduated, and withdrawn academy enrollments."""
    for eid, sid, site_id, track, ey, paid, yrs, status in page_rows(
        db,
        '''SELECT id,student,settlement,track,enrolled_year,tuition_paid,years_completed,status
           FROM academy_enrollments ORDER BY status='enrolled' DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Enroll #{eid} | student #{sid} (site #{site_id}) | {track} | '
            f'yr {ey} ({yrs}y, paid {paid}) | {status}'
        )
