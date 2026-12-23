"""River ferry crossings, seasonal passenger tolls, and monsoon suspensions.

Implements Sections 026, 052, and 076 of the Mandate of Eternity specification:
- Logs `ferry_crossings` recording passenger volume, integer fare revenue, and
  operational status (`running`, `delayed`, `suspended`).
- Responds directly to `climate_year_states` monsoons/frosts and nearby closed
  `crossing_bridges` that increase ferry demand.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ferry_crossings(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    ferryman INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    passengers INTEGER NOT NULL CHECK(passengers>=0),
    fare_revenue INTEGER NOT NULL CHECK(fare_revenue>=0),
    status TEXT NOT NULL CHECK(status IN ('running','delayed','suspended'))
);
CREATE INDEX fx_by_site_yr ON ferry_crossings(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class FerryLog:
    """Compact summary of a river ferry operating year."""
    passengers: int
    fare_revenue: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_ferries(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_bridges = _has_table(db, 'crossing_bridges')
    for (site_id,) in sites:
        rng = rng_for(seed, 'ferry-crossing', site_id, year)
        if rng.randrange(100) >= 28:
            continue
        pilot = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not pilot:
            continue
        pid = pilot[0]
        weather_bad = False
        if has_clim and db.execute(
            "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime IN ('monsoon','frost')",
            (site_id, year),
        ).fetchone():
            weather_bad = True
        bridge_closed = False
        if has_bridges and db.execute(
            "SELECT 1 FROM crossing_bridges WHERE settlement=? AND status='closed' LIMIT 1",
            (site_id,),
        ).fetchone():
            bridge_closed = True
        if weather_bad and rng.randrange(100) < 42:
            status = 'suspended'
            pax = 0
            rev = 0
        elif weather_bad:
            status = 'delayed'
            pax = 25 + rng.randrange(60)
            rev = pax * 2
        else:
            status = 'running'
            surge = 45 if bridge_closed else 0
            pax = 40 + rng.randrange(90) + surge
            rev = pax * 2
        db.execute(
            '''INSERT INTO ferry_crossings(settlement,ferryman,year,passengers,fare_revenue,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, pax, rev, status),
        )


def step(world, year):
    if not rules.get(world.db, 'ferry-crossings-enabled'):
        return
    _step_ferries(world.db, year, world.seed)


def inspect(db, page=1):
    """Display river ferry crossings, passenger counts, and revenue."""
    for fid, site_id, pid, yr, pax, rev, status in page_rows(
        db,
        '''SELECT id,settlement,ferryman,year,passengers,fare_revenue,status
           FROM ferry_crossings ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Ferry #{fid} | site #{site_id} pilot #{pid} yr {yr} | '
            f'pax={pax} coin={rev} ({status})'
        )
