"""Exclusive meditation retreat sessions with interruption tracking and progress logs.

Implements Sections 013, 048, and 072 of the Mandate of Eternity specification:
- Enforces exclusive active sessions (`one_active_retreat_person`) so a person
  cannot double-book concurrent retreats.
- Interrupts retreats deterministically on strained household obligations or
  participant death, preserving partial progress cleanly.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE retreat_sessions(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    started_year INTEGER NOT NULL,
    planned_end_year INTEGER NOT NULL,
    ended_year INTEGER,
    progress_gained INTEGER NOT NULL DEFAULT 0 CHECK(progress_gained>=0),
    status TEXT NOT NULL CHECK(status IN ('active','completed','interrupted_obligation','interrupted_death')),
    CHECK(planned_end_year>started_year)
);
CREATE UNIQUE INDEX one_active_retreat_person
    ON retreat_sessions(person) WHERE status='active';
CREATE INDEX rs_by_status ON retreat_sessions(status,planned_end_year);
"""


@dataclass(frozen=True)
class RetreatStep:
    """Compact summary of an annual retreat resolution pass."""
    completed: int
    interrupted: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _advance_retreats(db, year):
    rows = db.execute(
        '''SELECT r.id,r.person,r.planned_end_year,r.progress_gained,p.death
           FROM retreat_sessions r
           JOIN people p ON p.id=r.person
           WHERE r.status='active'
           ORDER BY r.id LIMIT 32'''
    ).fetchall()
    has_obl = _has_table(db, 'household_obligations')
    completed = 0
    interrupted = 0
    for rid, pid, end_y, prog, death in rows:
        if death is not None:
            db.execute(
                "UPDATE retreat_sessions SET status='interrupted_death',ended_year=? WHERE id=?",
                (year, rid),
            )
            interrupted += 1
            continue
        if has_obl:
            strained = db.execute(
                "SELECT 1 FROM household_obligations WHERE sponsor=? AND status='strained' LIMIT 1",
                (pid,),
            ).fetchone()
            if strained:
                db.execute(
                    "UPDATE retreat_sessions SET status='interrupted_obligation',ended_year=? WHERE id=?",
                    (year, rid),
                )
                interrupted += 1
                continue
        new_prog = prog + 12
        if year >= end_y:
            db.execute(
                '''UPDATE retreat_sessions
                   SET progress_gained=?,status='completed',ended_year=? WHERE id=?''',
                (new_prog, year, rid),
            )
            completed += 1
        else:
            db.execute(
                'UPDATE retreat_sessions SET progress_gained=? WHERE id=?',
                (new_prog, rid),
            )
    return RetreatStep(completed, interrupted)


def _open_retreats(db, year, seed):
    candidates = db.execute(
        '''SELECT p.id,p.home FROM people p
           WHERE p.death IS NULL AND p.realm>=1
             AND NOT EXISTS (
                 SELECT 1 FROM retreat_sessions r WHERE r.person=p.id AND r.status='active'
             )
           ORDER BY p.realm DESC,p.id LIMIT 12'''
    ).fetchall()
    for pid, site_id in candidates:
        rng = rng_for(seed, 'retreat-open', pid, year)
        if rng.randrange(100) >= 20:
            continue
        dur = 2 + rng.randrange(4)
        db.execute(
            '''INSERT OR IGNORE INTO retreat_sessions
               (person,settlement,started_year,planned_end_year,progress_gained,status)
               VALUES(?,?,?,?,0,'active')''',
            (pid, site_id, year, year + dur),
        )


def step(world, year):
    if not rules.get(world.db, 'meditation-retreats-enabled'):
        return
    _advance_retreats(world.db, year)
    _open_retreats(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active, completed, and interrupted meditation retreat sessions."""
    for rid, pid, site_id, sy, pey, prog, status in page_rows(
        db,
        '''SELECT id,person,settlement,started_year,planned_end_year,progress_gained,status
           FROM retreat_sessions ORDER BY status='active' DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Retreat #{rid} | person #{pid} (site #{site_id}) yr {sy}-{pey} | '
            f'prog +{prog} | {status}'
        )
