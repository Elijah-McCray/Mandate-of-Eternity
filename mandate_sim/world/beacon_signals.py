"""Signal beacon relay transmissions and weather visibility degradation logs.

Implements Sections 026, 052, and 076 of the Mandate of Eternity specification:
- Logs `beacon_transmissions` relaying `watch_alarms` escalations or routine
  border checks between watch posts.
- Tracks visibility attenuation (`clear`, `obscured`, `failed`) driven by
  same-year `climate_year_states` hazards.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE beacon_transmissions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    keeper INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    signal_kind TEXT NOT NULL CHECK(signal_kind IN ('alarm_relay','border_check','pass_clear')),
    hops INTEGER NOT NULL CHECK(hops>=1),
    visibility TEXT NOT NULL CHECK(visibility IN ('clear','obscured','failed'))
);
CREATE INDEX bt_by_site_yr ON beacon_transmissions(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class BeaconRelay:
    """Compact summary of a signal beacon relay transmission."""
    signal_kind: str
    hops: int
    visibility: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_beacons(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_alarms = _has_table(db, 'watch_alarms')
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'beacon-relay', site_id, year)
        if rng.randrange(100) >= 25:
            continue
        keeper = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not keeper:
            continue
        pid = keeper[0]
        if has_alarms and db.execute(
            "SELECT 1 FROM watch_alarms WHERE settlement=? AND year=? AND outcome='escalated' LIMIT 1",
            (site_id, year),
        ).fetchone():
            signal = 'alarm_relay'
        elif rng.randrange(100) < 55:
            signal = 'border_check'
        else:
            signal = 'pass_clear'
        weather_bad = False
        if has_clim and db.execute(
            "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime IN ('monsoon','frost')",
            (site_id, year),
        ).fetchone():
            weather_bad = True
        hops = 1 + rng.randrange(5)
        if weather_bad and rng.randrange(100) < 35:
            vis = 'failed'
        elif weather_bad:
            vis = 'obscured'
        else:
            vis = 'clear'
        db.execute(
            '''INSERT INTO beacon_transmissions(settlement,keeper,year,signal_kind,hops,visibility)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, signal, hops, vis),
        )


def step(world, year):
    if not rules.get(world.db, 'beacon-signals-enabled'):
        return
    _step_beacons(world.db, year, world.seed)


def inspect(db, page=1):
    """Display signal beacon relay transmissions and visibility."""
    for bid, site_id, pid, yr, signal, hops, vis in page_rows(
        db,
        '''SELECT id,settlement,keeper,year,signal_kind,hops,visibility
           FROM beacon_transmissions ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Beacon #{bid} | site #{site_id} keeper #{pid} yr {yr} | '
            f'{signal} hops={hops} ({vis})'
        )
