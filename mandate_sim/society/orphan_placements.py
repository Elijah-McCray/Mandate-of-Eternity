"""Orphan ward placements, civic stipends, and apprenticeship handoff ledgers.

Implements Sections 010, 053, and 073 of the Mandate of Eternity specification:
- Logs `orphan_placements` recording ward guardianship (`clan_hall`, `charity_hall`,
  `artisan_house`, `sect_outer`), annual stipend, and placement outcome
  (`active`, `apprenticed`, `emancipated`, `unfunded`).
- Links apprenticeship transitions when `mentor_contracts` is present.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE orphan_placements(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    caretaker INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    ward_kind TEXT NOT NULL CHECK(ward_kind IN ('clan_hall','charity_hall','artisan_house','sect_outer')),
    stipend INTEGER NOT NULL CHECK(stipend>=0),
    outcome TEXT NOT NULL CHECK(outcome IN ('active','apprenticed','emancipated','unfunded'))
);
CREATE INDEX op_by_site_yr ON orphan_placements(settlement,year DESC,id DESC);
"""

WARDS = ('clan_hall', 'charity_hall', 'artisan_house', 'sect_outer')


@dataclass(frozen=True)
class PlacementSummary:
    """Compact summary of an orphan ward placement record."""
    ward_kind: str
    stipend: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_placements(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_mentors = _has_table(db, 'mentor_contracts')
    for (site_id,) in sites:
        rng = rng_for(seed, 'orphan-ward', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        caretaker = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not caretaker:
            continue
        pid = caretaker[0]
        ward = WARDS[rng.randrange(len(WARDS))]
        has_mentor = bool(
            has_mentors
            and db.execute(
                'SELECT 1 FROM mentor_contracts LIMIT 1',
            ).fetchone()
        )
        roll = rng.randrange(100)
        if has_mentor and roll < 32:
            outcome = 'apprenticed'
            stipend = 6 + rng.randrange(8)
        elif roll < 68:
            outcome = 'active'
            stipend = 4 + rng.randrange(10)
        elif roll < 88:
            outcome = 'emancipated'
            stipend = 2 + rng.randrange(5)
        else:
            outcome = 'unfunded'
            stipend = 0
        db.execute(
            '''INSERT INTO orphan_placements(settlement,caretaker,year,ward_kind,stipend,outcome)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, ward, stipend, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'orphan-placements-enabled'):
        return
    _step_placements(world.db, year, world.seed)


def inspect(db, page=1):
    """Display orphan ward placements, stipends, and transition outcomes."""
    for oid, site_id, pid, yr, ward, stipend, out in page_rows(
        db,
        '''SELECT id,settlement,caretaker,year,ward_kind,stipend,outcome
           FROM orphan_placements ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Placement #{oid} | site #{site_id} caretaker #{pid} yr {yr} | '
            f'{ward} stipend={stipend} ({out})'
        )
