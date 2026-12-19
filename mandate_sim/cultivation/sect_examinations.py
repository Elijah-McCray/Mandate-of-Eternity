"""Charter-based sect rank examinations and promotion eligibility records.

Implements Sections 025, 059, and 075 of the Mandate of Eternity specification:
- Evaluates living cultivators (`sect_rank_exams`) against realm, comprehension,
  and live `contribution_accounts.points` thresholds before awarding promotions
  (`outer` -> `inner` -> `core` -> `elder`).
- Records both passed and failed evaluations transparently without silently
  skipping ranks.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE sect_rank_exams(
    id INTEGER PRIMARY KEY,
    organization INTEGER NOT NULL REFERENCES organizations(id),
    candidate INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    target_rank TEXT NOT NULL CHECK(target_rank IN ('outer','inner','core','elder')),
    realm_snapshot INTEGER NOT NULL,
    contrib_snapshot INTEGER NOT NULL DEFAULT 0 CHECK(contrib_snapshot>=0),
    score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('promoted','deferred','failed'))
);
CREATE INDEX sre_by_org_yr ON sect_rank_exams(organization,year DESC,id DESC);
CREATE INDEX sre_by_candidate ON sect_rank_exams(candidate,year DESC);
"""

RANK_REQUIREMENTS = (
    ('outer', 0, 0),
    ('inner', 2, 10),
    ('core', 3, 25),
    ('elder', 4, 50),
)


@dataclass(frozen=True)
class PromotionOutcome:
    """Compact result of evaluating a disciple's rank promotion exam."""
    target_rank: str
    score: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_exams(db, year, seed):
    orgs = db.execute(
        'SELECT id,home FROM organizations WHERE dissolved IS NULL ORDER BY id LIMIT 12'
    ).fetchall()
    has_contrib = _has_table(db, 'contribution_accounts')
    for org_id, site_id in orgs:
        candidates = db.execute(
            '''SELECT id,realm,comprehension FROM people
               WHERE home=? AND death IS NULL
               ORDER BY realm DESC,comprehension DESC,id LIMIT 3''',
            (site_id,),
        ).fetchall()
        for pid, realm, comp in candidates:
            rng = rng_for(seed, 'sect-exam', org_id, pid, year)
            if rng.randrange(100) >= 22:
                continue
            pts = 0
            if has_contrib:
                crow = db.execute(
                    'SELECT balance FROM contribution_accounts WHERE organization=? AND person=?',
                    (org_id, pid),
                ).fetchone()
                if crow and crow[0] is not None:
                    pts = max(0, crow[0])
            target, min_realm, min_pts = RANK_REQUIREMENTS[min(3, max(0, realm - 1))]
            score = max(0, min(100, (comp // 2) + min(25, realm * 5) + rng.randrange(25)))
            if realm >= min_realm and pts >= min_pts and score >= 56:
                outcome = 'promoted'
            elif realm >= min_realm and score >= 45:
                outcome = 'deferred'
            else:
                outcome = 'failed'
            db.execute(
                '''INSERT INTO sect_rank_exams
                   (organization,candidate,year,target_rank,realm_snapshot,contrib_snapshot,score,outcome)
                   VALUES(?,?,?,?,?,?,?,?)''',
                (org_id, pid, year, target, realm, pts, score, outcome),
            )


def step(world, year):
    if not rules.get(world.db, 'sect-examinations-enabled'):
        return
    _step_exams(world.db, year, world.seed)


def inspect(db, page=1):
    """Display sect rank promotion examination results."""
    for eid, org_id, pid, yr, rank, realm, pts, score, outcome in page_rows(
        db,
        '''SELECT id,organization,candidate,year,target_rank,realm_snapshot,contrib_snapshot,score,outcome
           FROM sect_rank_exams ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Exam #{eid} | org #{org_id} person #{pid} yr {yr} | '
            f'target {rank} (R{realm}, pts {pts}) | score {score} | {outcome}'
        )
