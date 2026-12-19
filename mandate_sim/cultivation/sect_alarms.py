"""Perimeter watch alarms triggered by real hazards, skirmishes, and pollution spikes.

Implements Sections 022, 056, and 059 of the Mandate of Eternity specification:
- Logs explicit `watch_alarms` tied to real local signals (`climate_year_states`
  severe weather, `caravan_escorts` skirmishes, `ecological_pollution_sites`
  critical load, or `water_wells` contamination).
- Tracks guard response outcomes (`responded`, `escalated`, `false_alarm`)
  deterministically.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE watch_alarms(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    signal_kind TEXT NOT NULL CHECK(signal_kind IN ('weather_hazard','route_skirmish','pollution_spike','well_alert','night_watch')),
    severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 5),
    outcome TEXT NOT NULL CHECK(outcome IN ('responded','escalated','false_alarm'))
);
CREATE INDEX wa_by_site_yr ON watch_alarms(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class AlarmEntry:
    """Compact summary of a raised perimeter watch alarm."""
    signal_kind: str
    severity: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_alarms(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_esc = _has_table(db, 'caravan_escorts')
    has_poll = _has_table(db, 'ecological_pollution_sites')
    has_well = _has_table(db, 'water_wells')
    for (site_id,) in sites:
        signal = None
        severity = 1
        if has_esc and db.execute(
            "SELECT 1 FROM caravan_escorts WHERE origin_site=? AND year=? AND outcome='skirmish' LIMIT 1",
            (site_id, year),
        ).fetchone():
            signal, severity = 'route_skirmish', 4
        elif has_well and db.execute(
            "SELECT 1 FROM water_wells WHERE settlement=? AND status IN ('dry','contaminated')",
            (site_id,),
        ).fetchone():
            signal, severity = 'well_alert', 3
        elif has_poll and db.execute(
            "SELECT 1 FROM ecological_pollution_sites WHERE settlement=? AND status='critical'",
            (site_id,),
        ).fetchone():
            signal, severity = 'pollution_spike', 4
        elif has_clim and db.execute(
            "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime IN ('monsoon','frost')",
            (site_id, year),
        ).fetchone():
            signal, severity = 'weather_hazard', 3
        if not signal:
            rng = rng_for(seed, 'alarm-watch', site_id, year)
            if rng.randrange(100) >= 15:
                continue
            signal, severity = 'night_watch', 1
        rng = rng_for(seed, 'alarm-resp', site_id, signal, year)
        if signal == 'night_watch':
            outcome = 'false_alarm'
        elif rng.randrange(100) < 75:
            outcome = 'responded'
        else:
            outcome = 'escalated'
        db.execute(
            '''INSERT INTO watch_alarms(settlement,year,signal_kind,severity,outcome)
               VALUES(?,?,?,?,?)''',
            (site_id, year, signal, severity, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'sect-alarms-enabled'):
        return
    _step_alarms(world.db, year, world.seed)


def inspect(db, page=1):
    """Display perimeter watch alarms and guard response outcomes."""
    for aid, site_id, yr, sig, sev, outcome in page_rows(
        db,
        '''SELECT id,settlement,year,signal_kind,severity,outcome
           FROM watch_alarms ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Alarm #{aid} | site #{site_id} yr {yr} | {sig} (S{sev}) | {outcome}'
        )
