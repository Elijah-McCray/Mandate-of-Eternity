"""Guild master election proceedings, voter turnout, and succession outcomes.

Implements Sections 025, 059, and 075 of the Mandate of Eternity specification:
- Logs `guild_election_logs` recording guild leadership elections with turnout,
  integer vote margin, and status (`elected`, `contested`, `interim_appointed`).
- Links contested outcomes to elevated `watch_alarms` or low local stability.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE guild_election_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    winner INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    turnout INTEGER NOT NULL CHECK(turnout>=1),
    margin INTEGER NOT NULL CHECK(margin>=0),
    outcome TEXT NOT NULL CHECK(outcome IN ('elected','contested','interim_appointed'))
);
CREATE INDEX gel_by_site_yr ON guild_election_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ElectionSummary:
    """Compact summary of a guild master election outcome."""
    turnout: int
    margin: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_elections(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_alarms = _has_table(db, 'watch_alarms')
    for (site_id,) in sites:
        rng = rng_for(seed, 'guild-election', site_id, year)
        if rng.randrange(100) >= 20:
            continue
        winner = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM guild_members m JOIN guilds g ON g.id=m.guild WHERE m.person=people.id AND m.left IS NULL AND g.closed IS NULL AND g.settlement=people.home) ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not winner:
            continue
        pid, comp = winner
        stressed = bool(
            has_alarms
            and db.execute(
                "SELECT 1 FROM watch_alarms WHERE settlement=? AND year=? AND outcome='escalated' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        turnout = 10 + rng.randrange(36)
        roll = rng.randrange(100) + min(12, comp // 8)
        if stressed and roll < 45:
            outcome = 'contested'
            margin = rng.randrange(3)
        elif roll >= 32:
            outcome = 'elected'
            margin = 2 + rng.randrange(max(3, turnout // 3))
        else:
            outcome = 'interim_appointed'
            margin = 0
        db.execute(
            '''INSERT INTO guild_election_logs(settlement,winner,year,turnout,margin,outcome)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, turnout, margin, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'guild-elections-enabled'):
        return
    _step_elections(world.db, year, world.seed)


def inspect(db, page=1):
    """Display guild master election proceedings and succession outcomes."""
    for eid, site_id, pid, yr, turnout, margin, out in page_rows(
        db,
        '''SELECT id,settlement,winner,year,turnout,margin,outcome
           FROM guild_election_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Election #{eid} | site #{site_id} winner #{pid} yr {yr} | '
            f'turnout={turnout} margin={margin} ({out})'
        )
