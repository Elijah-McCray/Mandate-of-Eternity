"""Persistent individual goals, commitments, conflicting-obligation triage, and memory feedback.

Implements Sections 029, 061, and 074 of the Mandate of Eternity specification:
- Gives living individuals durable multi-year `personal_commitments` with
  explicit priority, deadline year, and goal kind (`cultivate_breakthrough`,
  `support_household`, `serve_sect`, `repay_debt`, `explore_ruin`).
- Resolves competing commitments deterministically under resource/deadline
  pressure without silently overwriting prior vows.
- Feeds fulfilled and broken commitment outcomes into `decision_engine.py`
  so past successes and failures measurably shift future behavior.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE personal_commitments(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    goal_kind TEXT NOT NULL CHECK(goal_kind IN (
        'cultivate_breakthrough','support_household','serve_sect','repay_debt','explore_ruin'
    )),
    priority INTEGER NOT NULL CHECK(priority BETWEEN 1 AND 5),
    created_year INTEGER NOT NULL,
    deadline_year INTEGER NOT NULL,
    progress_pct INTEGER NOT NULL DEFAULT 0 CHECK(progress_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','fulfilled','deferred','broken')),
    CHECK(deadline_year>created_year)
);
CREATE TABLE commitment_memory_impacts(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    commitment INTEGER NOT NULL REFERENCES personal_commitments(id),
    year INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('fulfilled','broken')),
    bias_action TEXT NOT NULL CHECK(bias_action IN ('seclude','care_household','serve_institution','work_trade','explore_lead')),
    weight_delta INTEGER NOT NULL CHECK(weight_delta BETWEEN -15 AND 15)
);
CREATE INDEX pc_by_person_status ON personal_commitments(person,status,priority DESC);
CREATE INDEX cmi_by_person_yr ON commitment_memory_impacts(person,year DESC,id DESC);
"""

GOALS = (
    ('cultivate_breakthrough', 'seclude'),
    ('support_household', 'care_household'),
    ('serve_sect', 'serve_institution'),
    ('repay_debt', 'work_trade'),
    ('explore_ruin', 'explore_lead'),
)

GOAL_TO_ACTION = dict(GOALS)


@dataclass(frozen=True)
class CommitmentPulse:
    """Compact memory adjustment returned for a single person."""
    bias_action: str
    delta: int


def _open_commitments(db, year, seed):
    people = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL AND (?-birth)>=16
           ORDER BY realm DESC,id LIMIT 24''',
        (year,),
    ).fetchall()
    for pid, site_id, realm in people:
        active_cnt = db.execute(
            "SELECT count(*) FROM personal_commitments WHERE person=? AND status='active'",
            (pid,),
        ).fetchone()[0]
        if active_cnt >= 2:
            continue
        rng = rng_for(seed, 'commit-open', pid, year)
        if rng.randrange(100) >= 35:
            continue
        goal_kind, _ = GOALS[rng.randrange(len(GOALS))]
        prio = 1 + rng.randrange(5)
        span = 3 + rng.randrange(7)
        db.execute(
            '''INSERT INTO personal_commitments
               (person,settlement,goal_kind,priority,created_year,deadline_year,progress_pct,status)
               VALUES(?,?,?,?,?,?,0,'active')''',
            (pid, site_id, goal_kind, prio, year, year + span),
        )


def _advance_and_triage(db, year, seed):
    rows = db.execute(
        '''SELECT pc.id,pc.person,pc.goal_kind,pc.priority,pc.deadline_year,pc.progress_pct,p.death
           FROM personal_commitments pc
           JOIN people p ON p.id=pc.person
           WHERE pc.status='active'
           ORDER BY pc.person,pc.priority DESC,pc.deadline_year,pc.id LIMIT 64'''
    ).fetchall()
    seen_person = set()
    for cid, pid, goal, prio, deadline, prog, death in rows:
        if death is not None:
            db.execute("UPDATE personal_commitments SET status='broken' WHERE id=?", (cid,))
            continue
        # Only the top-priority active commitment receives full focus per year.
        top_focus = pid not in seen_person
        seen_person.add(pid)
        rng = rng_for(seed, 'commit-step', cid, year)
        gain = (22 + rng.randrange(20)) if top_focus else rng.randrange(9)
        new_prog = min(100, prog + gain)
        action = GOAL_TO_ACTION[goal]
        if new_prog >= 100:
            db.execute(
                "UPDATE personal_commitments SET progress_pct=100,status='fulfilled' WHERE id=?",
                (cid,),
            )
            db.execute(
                '''INSERT INTO commitment_memory_impacts(person,commitment,year,outcome,bias_action,weight_delta)
                   VALUES(?,?,?,'fulfilled',?,?)''',
                (pid, cid, year, action, 6 + prio),
            )
        elif year >= deadline:
            db.execute(
                "UPDATE personal_commitments SET progress_pct=?,status='broken' WHERE id=?",
                (new_prog, cid),
            )
            db.execute(
                '''INSERT INTO commitment_memory_impacts(person,commitment,year,outcome,bias_action,weight_delta)
                   VALUES(?,?,?,'broken',?,?)''',
                (pid, cid, year, action, -(5 + prio)),
            )
        else:
            db.execute(
                'UPDATE personal_commitments SET progress_pct=? WHERE id=?',
                (new_prog, cid),
            )


def step(world, year):
    if not rules.get(world.db, 'personal-commitments-enabled'):
        return
    _advance_and_triage(world.db, year, world.seed)
    _open_commitments(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active and recently resolved personal commitments and goals."""
    for cid, pid, site_id, goal, prio, cy, dy, prog, status in page_rows(
        db,
        '''SELECT id,person,settlement,goal_kind,priority,created_year,deadline_year,progress_pct,status
           FROM personal_commitments ORDER BY status='active' DESC,priority DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Commitment #{cid} | person #{pid} (site #{site_id}) | {goal} (P{prio}) | '
            f'yr {cy}-{dy} | {prog}% | {status}'
        )
