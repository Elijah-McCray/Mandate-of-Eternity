"""Municipal night watch patrol logs, incident counts, and curfew enforcement.

Implements Sections 028, 059, and 076 of the Mandate of Eternity specification:
- Logs `night_patrol_logs` recording shifts across settlements with incident
  counts, detentions, and shift status (`quiet`, `incident`, `short_staffed`).
- Escalates incident likelihood when same-year `watch_alarms` escalated.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE night_patrol_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    captain INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    incidents INTEGER NOT NULL CHECK(incidents>=0),
    detentions INTEGER NOT NULL CHECK(detentions>=0),
    status TEXT NOT NULL CHECK(status IN ('quiet','incident','short_staffed'))
);
CREATE INDEX npl_by_site_yr ON night_patrol_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class PatrolSummary:
    """Compact summary of an annual night patrol ledger entry."""
    incidents: int
    detentions: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_patrols(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_alarms = _has_table(db, 'watch_alarms')
    for (site_id,) in sites:
        rng = rng_for(seed, 'night-patrol', site_id, year)
        if rng.randrange(100) >= 25:
            continue
        captain = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not captain:
            continue
        pid = captain[0]
        escalated = bool(
            has_alarms
            and db.execute(
                "SELECT 1 FROM watch_alarms WHERE settlement=? AND year=? AND outcome='escalated' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        roll = rng.randrange(100)
        if escalated or roll < 28:
            status = 'incident'
            incidents = 1 + rng.randrange(4) + (2 if escalated else 0)
            detentions = rng.randrange(incidents + 1)
        elif roll < 84:
            status = 'quiet'
            incidents = 0
            detentions = 0
        else:
            status = 'short_staffed'
            incidents = 0
            detentions = 0
        db.execute(
            '''INSERT INTO night_patrol_logs(settlement,captain,year,incidents,detentions,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, incidents, detentions, status),
        )


def step(world, year):
    if not rules.get(world.db, 'night-patrols-enabled'):
        return
    _step_patrols(world.db, year, world.seed)


def inspect(db, page=1):
    """Display municipal night patrol logs, incidents, and detentions."""
    for nid, site_id, pid, yr, inc, det, status in page_rows(
        db,
        '''SELECT id,settlement,captain,year,incidents,detentions,status
           FROM night_patrol_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Patrol #{nid} | site #{site_id} captain #{pid} yr {yr} | '
            f'inc={inc} det={det} ({status})'
        )
