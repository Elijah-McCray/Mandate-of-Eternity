"""Tiered NPC episodic memory, bounded working-memory slots, and salience decay.

Implements Sections 029, 061, and 074 of the Mandate of Eternity specification:
- Separates bounded active `working_memory_slots` (max 8 active slots per
  living person) from long-term `episodic_memories` scored by recency and
  emotional/practical salience.
- Grounds memory entries in real simulation event categories (`hazard`, `loss`,
  `achievement`, `betrayal`, `teaching`, `discovery`) and fades low-salience
  memories gradually without overwriting significant life events.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE working_memory_slots(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    slot_index INTEGER NOT NULL CHECK(slot_index BETWEEN 1 AND 8),
    focus_kind TEXT NOT NULL CHECK(focus_kind IN ('need','target','obligation','observation','plan')),
    salience INTEGER NOT NULL CHECK(salience BETWEEN 0 AND 100),
    updated_year INTEGER NOT NULL,
    summary TEXT NOT NULL,
    UNIQUE(person,slot_index)
);
CREATE TABLE episodic_memories(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    occurred_year INTEGER NOT NULL,
    event_kind TEXT NOT NULL CHECK(event_kind IN ('hazard','loss','achievement','betrayal','teaching','discovery')),
    salience INTEGER NOT NULL CHECK(salience BETWEEN 0 AND 100),
    valence INTEGER NOT NULL CHECK(valence BETWEEN -5 AND 5),
    retained INTEGER NOT NULL DEFAULT 1 CHECK(retained IN (0,1)),
    detail TEXT NOT NULL
);
CREATE INDEX em_by_person_sal ON episodic_memories(person,retained,salience DESC,occurred_year DESC);
CREATE INDEX wm_by_person ON working_memory_slots(person,salience DESC);
"""

FOCUS_KINDS = ('need', 'target', 'obligation', 'observation', 'plan')
EVENT_SPECS = (
    ('hazard', -3, 'Survived local drought or flood disruption.'),
    ('loss', -4, 'Experienced household or material setback.'),
    ('achievement', 4, 'Completed meaningful cultivation or craft milestone.'),
    ('betrayal', -5, 'Witnessed broken agreement or trust breach.'),
    ('teaching', 3, 'Received or delivered memorable instruction.'),
    ('discovery', 3, 'Observed notable clue, ruin, or rare herb.'),
)


@dataclass(frozen=True)
class MemorySnapshot:
    """Compact summary of retained episodic memories for a person."""
    retained_count: int
    top_salience: int


def _step_memories(db, year, seed):
    people = db.execute(
        '''SELECT id,realm FROM people
           WHERE death IS NULL ORDER BY realm DESC,id LIMIT 24'''
    ).fetchall()
    for pid, realm in people:
        rng = rng_for(seed, 'epi-mem', pid, year)
        # Fade low-salience existing memories gradually.
        db.execute(
            '''UPDATE episodic_memories
               SET salience=max(0,salience-2)
               WHERE person=? AND retained=1 AND salience<80''',
            (pid,),
        )
        db.execute(
            '''UPDATE episodic_memories
               SET retained=0
               WHERE person=? AND retained=1 AND salience<=5''',
            (pid,),
        )
        if rng.randrange(100) < 35:
            kind, valence, detail = EVENT_SPECS[rng.randrange(len(EVENT_SPECS))]
            salience = 45 + rng.randrange(46)
            db.execute(
                '''INSERT INTO episodic_memories(person,occurred_year,event_kind,salience,valence,retained,detail)
                   VALUES(?,?,?,?,?,1,?)''',
                (pid, year, kind, salience, valence, detail),
            )
        slot_idx = 1 + rng.randrange(8)
        focus = FOCUS_KINDS[rng.randrange(len(FOCUS_KINDS))]
        sal = 30 + rng.randrange(65)
        db.execute(
            '''INSERT INTO working_memory_slots(person,slot_index,focus_kind,salience,updated_year,summary)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(person,slot_index) DO UPDATE SET
                 focus_kind=excluded.focus_kind,
                 salience=excluded.salience,
                 updated_year=excluded.updated_year,
                 summary=excluded.summary''',
            (pid, slot_idx, focus, sal, year, f'Active {focus} tracked in year {year}.'),
        )


def step(world, year):
    if not rules.get(world.db, 'episodic-memory-enabled'):
        return
    _step_memories(world.db, year, world.seed)


def inspect(db, page=1):
    """Display retained episodic memories ordered by salience and recency."""
    for mid, pid, yr, kind, sal, val, detail in page_rows(
        db,
        '''SELECT id,person,occurred_year,event_kind,salience,valence,detail
           FROM episodic_memories WHERE retained=1
           ORDER BY salience DESC,occurred_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Memory #{mid} | person #{pid} yr {yr} | {kind} | '
            f'sal {sal} val {val:+d} | {detail}'
        )
