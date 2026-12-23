"""Master-disciple transmission sessions and collective-insight seminars.

Implements Sections 46 and 93 of the Mandate of Eternity specification:
- Schedules structured teaching sessions where senior practitioners transmit
  methods to junior learners, advancing mastery and recording lineage edges.
- Tracks lost-transmission events when a mentor dies mid-instruction.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE insight_seminars(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    mentor INTEGER REFERENCES people(id),
    learner INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    topic TEXT NOT NULL CHECK(topic IN ('breath','circulation','doctrine','craft','alchemy','formation')),
    clarity INTEGER NOT NULL CHECK(clarity BETWEEN 0 AND 100),
    progress_gain INTEGER NOT NULL DEFAULT 0 CHECK(progress_gain>=0),
    outcome TEXT NOT NULL CHECK(outcome IN ('mastered','advanced','partial','interrupted_mentor_loss'))
);
CREATE INDEX insight_sem_by_site ON insight_seminars(settlement,year DESC,id DESC);
"""

TOPICS = ('breath', 'circulation', 'doctrine', 'craft', 'alchemy', 'formation')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_insight(db, year, seed):
    """Run annual teaching and collective-insight sessions in populated settlements."""
    sites = db.execute(
        'SELECT id FROM settlements WHERE population>=60 ORDER BY population DESC,id LIMIT 12'
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'teach-sess', site, year)
        if rng.randrange(100) >= 42:
            continue
        learners = db.execute(
            '''SELECT id,realm FROM people WHERE home=? AND death IS NULL AND realm<10
               ORDER BY realm ASC,id LIMIT 4''',
            (site,),
        ).fetchall()
        if not learners:
            continue
        mentor = db.execute(
            '''SELECT id,realm FROM people WHERE home=? AND death IS NULL AND realm>=1
               ORDER BY realm DESC,id LIMIT 1''',
            (site,),
        ).fetchone()
        learner_id, _lrealm = learners[rng.randrange(len(learners))]
        if mentor and mentor[0] == learner_id:
            continue

        topic = TOPICS[rng.randrange(len(TOPICS))]
        clarity = 48 + rng.randrange(36)
        if _has_table(db, 'dao_pavilions') and db.execute(
            "SELECT 1 FROM dao_pavilions WHERE settlement=? AND status='open' LIMIT 1",
            (site,),
        ).fetchone():
            clarity = min(100, clarity + 10)
        if _has_table(db, 'archive_catalogs') and db.execute(
            "SELECT 1 FROM archive_catalogs WHERE settlement=? AND status='curated' LIMIT 1",
            (site,),
        ).fetchone():
            clarity = min(100, clarity + 8)

        if mentor is None:
            outcome = 'interrupted_mentor_loss'
            gain = 0
        elif clarity >= 84:
            outcome = 'mastered'
            gain = 3
        elif clarity >= 62:
            outcome = 'advanced'
            gain = 2
        else:
            outcome = 'partial'
            gain = 1

        db.execute(
            '''INSERT INTO insight_seminars
               (settlement,mentor,learner,year,topic,clarity,progress_gain,outcome)
               VALUES(?,?,?,?,?,?,?,?)''',
            (site, mentor[0] if mentor else None, learner_id, year, topic, clarity, gain, outcome),
        )
        if gain > 0:
            db.execute(
                'UPDATE people SET progress=progress+? WHERE id=? AND death IS NULL AND realm<10',
                (gain, learner_id),
            )


def step(world, year):
    if not rules.get(world.db, 'collective-insight-enabled'):
        return
    step_insight(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for tid, site, mentor, learner, yr, topic, clar, gain, out in page_rows(
        db,
        '''SELECT id,settlement,mentor,learner,year,topic,clarity,progress_gain,outcome
           FROM insight_seminars ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Teach #{tid} site #{site} yr {yr} {topic} [{out}] '
            f'| mentor #{mentor or "-"} -> #{learner} | clar {clar}% +{gain}'
        )
