"""Scholarly colloquia, civic policy debates, and consensus outcome ledgers.

Implements Sections 016, 028, and 093 of the Mandate of Eternity specification:
- Logs `scholar_debate_logs` covering `governance`, `medicine`, `astronomy`,
  and `craft_standards` topics with turnout and outcome (`consensus`, `split`,
  `adjourned`).
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE scholar_debate_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    moderator INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    topic TEXT NOT NULL CHECK(topic IN ('governance','medicine','astronomy','craft_standards')),
    attendees INTEGER NOT NULL CHECK(attendees>=2),
    outcome TEXT NOT NULL CHECK(outcome IN ('consensus','split','adjourned'))
);
CREATE INDEX sdl_by_site_yr ON scholar_debate_logs(settlement,year DESC,id DESC);
"""

TOPICS = ('governance', 'medicine', 'astronomy', 'craft_standards')


@dataclass(frozen=True)
class DebateSummary:
    """Compact summary of a scholarly colloquium session."""
    topic: str
    attendees: int
    outcome: str


def _step_debates(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    for (site_id,) in sites:
        rng = rng_for(seed, 'scholar-debate', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        mod = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not mod:
            continue
        pid, comp = mod
        topic = TOPICS[rng.randrange(len(TOPICS))]
        att = 4 + rng.randrange(18)
        roll = rng.randrange(100) + min(14, comp // 6)
        if roll >= 56:
            outcome = 'consensus'
        elif roll >= 24:
            outcome = 'split'
        else:
            outcome = 'adjourned'
        db.execute(
            '''INSERT INTO scholar_debate_logs(settlement,moderator,year,topic,attendees,outcome)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, topic, att, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'scholar-debates-enabled'):
        return
    _step_debates(world.db, year, world.seed)


def inspect(db, page=1):
    """Display scholarly colloquia and debate resolution outcomes."""
    for did, site_id, pid, yr, topic, att, out in page_rows(
        db,
        '''SELECT id,settlement,moderator,year,topic,attendees,outcome
           FROM scholar_debate_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Debate #{did} | site #{site_id} mod #{pid} yr {yr} | '
            f'{topic} att={att} ({out})'
        )
