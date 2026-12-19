"""Formal Dao forum debates, participant rosters, and collective insight outcomes.

Implements Sections 016, 046, and 093 of the Mandate of Eternity specification:
- Models multi-participant scholarly debates (`dao_forum_sessions`,
  `dao_forum_participants`) held between living cultivators.
- Records explicit outcomes (`consensus`, `schism`, `inconclusive`) and modest
  comprehension/insight notes rather than free invisible power boosts.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE dao_forum_sessions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    topic TEXT NOT NULL CHECK(topic IN ('qi_balance','foundation_shape','alchemy_purity','array_stability','ethics')),
    participant_count INTEGER NOT NULL CHECK(participant_count>=2),
    insight_score INTEGER NOT NULL CHECK(insight_score BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('consensus','schism','inconclusive'))
);
CREATE TABLE dao_forum_participants(
    session INTEGER NOT NULL REFERENCES dao_forum_sessions(id),
    person INTEGER NOT NULL REFERENCES people(id),
    stance TEXT NOT NULL CHECK(stance IN ('orthodox','reform','pragmatic')),
    PRIMARY KEY(session,person)
);
CREATE INDEX dfs_by_site_yr ON dao_forum_sessions(settlement,year DESC,id DESC);
"""

TOPICS = ('qi_balance', 'foundation_shape', 'alchemy_purity', 'array_stability', 'ethics')
STANCES = ('orthodox', 'reform', 'pragmatic')


@dataclass(frozen=True)
class ForumOutcome:
    """Compact summary of a completed Dao forum session."""
    outcome: str
    insight_score: int


def _step_forums(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 10').fetchall()
    for (site_id,) in sites:
        rng = rng_for(seed, 'dao-forum', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        participants = db.execute(
            '''SELECT id,comprehension FROM people
               WHERE home=? AND death IS NULL AND realm>=1
               ORDER BY comprehension DESC,id LIMIT 4''',
            (site_id,),
        ).fetchall()
        if len(participants) < 2:
            continue
        avg_comp = sum(c for _, c in participants) // len(participants)
        insight = max(10, min(100, (avg_comp // 2) + rng.randrange(45)))
        if insight >= 68:
            outcome = 'consensus'
        elif insight <= 35:
            outcome = 'schism'
        else:
            outcome = 'inconclusive'
        topic = TOPICS[rng.randrange(len(TOPICS))]
        cur = db.execute(
            '''INSERT INTO dao_forum_sessions
               (settlement,year,topic,participant_count,insight_score,outcome)
               VALUES(?,?,?,?,?,?)''',
            (site_id, year, topic, len(participants), insight, outcome),
        )
        sid = cur.lastrowid
        for idx, (pid, _) in enumerate(participants):
            stance = STANCES[(rng.randrange(len(STANCES)) + idx) % len(STANCES)]
            db.execute(
                '''INSERT OR IGNORE INTO dao_forum_participants(session,person,stance)
                   VALUES(?,?,?)''',
                (sid, pid, stance),
            )


def step(world, year):
    if not rules.get(world.db, 'dao-debates-log-enabled'):
        return
    _step_forums(world.db, year, world.seed)


def inspect(db, page=1):
    """Display formal Dao forum debate sessions and outcomes."""
    for sid, site_id, yr, topic, pcnt, insight, outcome in page_rows(
        db,
        '''SELECT id,settlement,year,topic,participant_count,insight_score,outcome
           FROM dao_forum_sessions ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Forum #{sid} | site #{site_id} yr {yr} | {topic} ({pcnt} scholars) | '
            f'insight {insight} | {outcome}'
        )
