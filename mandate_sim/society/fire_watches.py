"""Settlement fire watch patrols, bucket-brigade readiness, and blaze logs.

Implements Sections 028, 052, and 076 of the Mandate of Eternity specification:
- Logs `fire_watch_logs` tracking brigade readiness and fire incident status
  (`ready`, `alert`, `blaze`).
- Raises blaze risk during `climate_year_states` drought regimes and when
  `water_wells` are dry.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE fire_watch_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    warden INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    brigade_size INTEGER NOT NULL CHECK(brigade_size>=1),
    status TEXT NOT NULL CHECK(status IN ('ready','alert','blaze'))
);
CREATE INDEX fwl_by_site_yr ON fire_watch_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class FireWatchEntry:
    """Compact summary of an annual settlement fire watch entry."""
    brigade_size: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_fire_watches(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_wells = _has_table(db, 'water_wells')
    for (site_id,) in sites:
        rng = rng_for(seed, 'fire-watch', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        warden = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not warden:
            continue
        pid = warden[0]
        drought = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='drought'",
                (site_id, year),
            ).fetchone()
        )
        dry_well = bool(
            has_wells
            and db.execute(
                "SELECT 1 FROM water_wells WHERE settlement=? AND status='dry'",
                (site_id,),
            ).fetchone()
        )
        brigade = 4 + rng.randrange(12)
        roll = rng.randrange(100)
        if (drought and dry_well) or (drought and roll < 22):
            status = 'blaze'
        elif drought or dry_well or roll < 20:
            status = 'alert'
        else:
            status = 'ready'
        db.execute(
            '''INSERT INTO fire_watch_logs(settlement,warden,year,brigade_size,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, brigade, status),
        )


def step(world, year):
    if not rules.get(world.db, 'fire-watches-enabled'):
        return
    _step_fire_watches(world.db, year, world.seed)


def inspect(db, page=1):
    """Display settlement fire watch patrols and blaze incidents."""
    for fid, site_id, pid, yr, bsize, status in page_rows(
        db,
        '''SELECT id,settlement,warden,year,brigade_size,status
           FROM fire_watch_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'FireWatch #{fid} | site #{site_id} warden #{pid} yr {yr} | '
            f'brigade={bsize} ({status})'
        )
