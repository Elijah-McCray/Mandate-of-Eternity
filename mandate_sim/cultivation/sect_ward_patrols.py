"""Sect perimeter ward patrols, formation sweep checks, and breach alerts.

Implements Sections 022, 056, and 097 of the Mandate of Eternity specification:
- Logs `ward_patrol_logs` recording integer ward strength (`0..100`) and
  perimeter status (`intact`, `flickering`, `breached`).
- Responds directly to `formation_calibrations` degraded drift and
  `watch_alarms` escalations.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ward_patrol_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    sentry INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    ward_strength INTEGER NOT NULL CHECK(ward_strength BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('intact','flickering','breached'))
);
CREATE INDEX wpl_by_site_yr ON ward_patrol_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class WardPatrolEntry:
    """Compact summary of a sect perimeter ward sweep."""
    ward_strength: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_ward_patrols(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_cal = _has_table(db, 'formation_calibrations')
    has_alarms = _has_table(db, 'watch_alarms')
    for (site_id,) in sites:
        rng = rng_for(seed, 'ward-patrol', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        sentry = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not sentry:
            continue
        pid = sentry[0]
        degraded = bool(
            has_cal
            and db.execute(
                "SELECT 1 FROM formation_calibrations WHERE settlement=? AND outcome='degraded' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        escalated = bool(
            has_alarms
            and db.execute(
                "SELECT 1 FROM watch_alarms WHERE settlement=? AND year=? AND outcome='escalated' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        penalty = (20 if degraded else 0) + (22 if escalated else 0)
        strength = max(5, min(100, 92 - rng.randrange(26) - penalty))
        if strength >= 68:
            status = 'intact'
        elif strength >= 40:
            status = 'flickering'
        else:
            status = 'breached'
        db.execute(
            '''INSERT INTO ward_patrol_logs(settlement,sentry,year,ward_strength,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, strength, status),
        )


def step(world, year):
    if not rules.get(world.db, 'ward-patrols-enabled'):
        return
    _step_ward_patrols(world.db, year, world.seed)


def inspect(db, page=1):
    """Display sect perimeter ward patrol logs."""
    for wid, site_id, pid, yr, strength, status in page_rows(
        db,
        '''SELECT id,settlement,sentry,year,ward_strength,status
           FROM ward_patrol_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'WardPatrol #{wid} | site #{site_id} sentry #{pid} yr {yr} | '
            f'strength={strength}% ({status})'
        )
