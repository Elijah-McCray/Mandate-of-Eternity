"""Post-house courier relay station readiness, remount counts, and feed logs.

Implements Sections 026, 052, and 106 of the Mandate of Eternity specification:
- Logs `courier_station_logs` tracking remount availability, upkeep spend, and
  relay readiness (`ready`, `strained`, `halted`).
- Responds directly to `granary_reserves` shortages and `courier_dispatches`
  losses.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE courier_station_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    stationmaster INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    mounts_ready INTEGER NOT NULL CHECK(mounts_ready>=0),
    upkeep_spent INTEGER NOT NULL CHECK(upkeep_spent>=0),
    readiness TEXT NOT NULL CHECK(readiness IN ('ready','strained','halted'))
);
CREATE INDEX csl_by_site_yr ON courier_station_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class StationStatus:
    """Compact summary of a courier relay station readiness audit."""
    mounts_ready: int
    upkeep_spent: int
    readiness: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_stations(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_granary = _has_table(db, 'granary_reserves')
    has_disp = _has_table(db, 'courier_dispatches')
    for (site_id,) in sites:
        rng = rng_for(seed, 'courier-station', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        sm = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not sm:
            continue
        pid = sm[0]
        empty = bool(
            has_granary
            and db.execute(
                "SELECT 1 FROM granary_reserves WHERE settlement=? AND status='empty' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        lost = bool(
            has_disp
            and db.execute(
                "SELECT 1 FROM courier_dispatches WHERE origin_site=? AND outcome='lost' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        if empty:
            readiness = 'halted'
            mounts = 0
            upkeep = 0
        elif lost or rng.randrange(100) < 26:
            readiness = 'strained'
            mounts = 2 + rng.randrange(5)
            upkeep = 6 + rng.randrange(8)
        else:
            readiness = 'ready'
            mounts = 6 + rng.randrange(10)
            upkeep = 8 + rng.randrange(12)
        db.execute(
            '''INSERT INTO courier_station_logs(settlement,stationmaster,year,mounts_ready,upkeep_spent,readiness)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, mounts, upkeep, readiness),
        )


def step(world, year):
    if not rules.get(world.db, 'courier-stations-enabled'):
        return
    _step_stations(world.db, year, world.seed)


def inspect(db, page=1):
    """Display post-house courier relay station readiness logs."""
    for sid, site_id, pid, yr, mounts, upkeep, ready in page_rows(
        db,
        '''SELECT id,settlement,stationmaster,year,mounts_ready,upkeep_spent,readiness
           FROM courier_station_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Station #{sid} | site #{site_id} master #{pid} yr {yr} | '
            f'mounts={mounts} upkeep={upkeep} ({ready})'
        )
