"""Formal Dao debates, collective insight gatherings and principle synthesis.

Implements Sections 046, 072 and 093 of the Mandate of Eternity specification:
- Periodic scholarly/cultivation debates hosted in settlements with multiple cultivators
- Scoring from realm, comprehension, and Dao understanding
- Mutual insight gains and occasional social bond formation
- Paginated observer inspection for recorded debates and outcomes
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE dao_debates(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    topic TEXT NOT NULL CHECK(topic IN (
        'qi_circulation','foundation_balance','stillness_and_motion',
        'dao_and_karma','alchemy_heat','inscription_form'
    )),
    first_speaker INTEGER NOT NULL REFERENCES people(id),
    second_speaker INTEGER NOT NULL REFERENCES people(id),
    winner INTEGER REFERENCES people(id),
    insight_gain INTEGER NOT NULL DEFAULT 0,
    outcome TEXT NOT NULL CHECK(outcome IN ('first_prevailed','second_prevailed','mutual_insight')),
    CHECK(first_speaker<>second_speaker)
);
CREATE INDEX dao_debates_by_site ON dao_debates(settlement,year DESC,id DESC);
"""

TOPICS = (
    'qi_circulation',
    'foundation_balance',
    'stillness_and_motion',
    'dao_and_karma',
    'alchemy_heat',
    'inscription_form',
)


def hold_debates(db, year, seed):
    """Convene occasional Dao debates in settlements with at least two cultivators."""
    sites = db.execute(
        '''SELECT home FROM people WHERE death IS NULL AND realm>=1 AND home IS NOT NULL
           GROUP BY home HAVING count(*)>=2 ORDER BY count(*) DESC,home LIMIT 8'''
    ).fetchall()
    held = 0
    for (site,) in sites:
        rng = rng_for(seed, 'dao-debate', site, year)
        if rng.randrange(100) >= 24:
            continue
        speakers = db.execute(
            '''SELECT
                id,
                realm,
                comprehension
            FROM people
               WHERE home=? AND death IS NULL AND realm>=1
               ORDER BY comprehension+realm*10 DESC,id LIMIT 8''',
            (site,),
        ).fetchall()
        if len(speakers) < 2:
            continue
        a = speakers[rng.randrange(len(speakers))]
        b_pool = [s for s in speakers if s[0] != a[0]]
        b = b_pool[rng.randrange(len(b_pool))]
        score_a = a[1] * 14 + a[2] + rng.randrange(-12, 15)
        score_b = b[1] * 14 + b[2] + rng.randrange(-12, 15)
        if abs(score_a - score_b) <= 10:
            outcome = 'mutual_insight'
            winner = None
            gain = 4
        elif score_a > score_b:
            outcome = 'first_prevailed'
            winner = a[0]
            gain = 3
        else:
            outcome = 'second_prevailed'
            winner = b[0]
            gain = 3
        topic = TOPICS[rng.randrange(len(TOPICS))]
        did = db.execute(
            '''INSERT INTO dao_debates
               (settlement,year,topic,first_speaker,second_speaker,winner,insight_gain,outcome)
               VALUES(?,?,?,?,?,?,?,?)''',
            (site, year, topic, a[0], b[0], winner, gain, outcome),
        ).lastrowid
        if a[1] < 4:
            db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10', (gain, a[0]))
        if b[1] < 4:
            db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10', (gain, b[0]))
        record(db, year, 'dao_debate_held', winner or a[0],
               f'Dao debate #{did} ({topic}) at settlement #{site}: {outcome}')
        held += 1
    return held


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'dao-debates-enabled'):
        return
    hold_debates(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,year,settlement,topic,first_speaker,second_speaker,outcome,insight_gain
                 FROM dao_debates WHERE settlement=? ORDER BY year DESC,id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,year,settlement,topic,first_speaker,second_speaker,outcome,insight_gain
                 FROM dao_debates ORDER BY year DESC,id DESC'''
        args = ()
    for did, yr, s_id, topic, a, b, out, gain in page_rows(db, sql, args, page):
        print(f'#{did} yr {yr} site #{s_id} | {topic}: #{a} vs #{b} -> {out} (+{gain})')
