"""Territorial boundary marker inspections, erosion logs, and encroachment audits.

Implements Sections 026, 052, and 076 of the Mandate of Eternity specification:
- Logs `boundary_inspections` tracking perimeter stone/ward marker status
  (`intact`, `eroded`, `disputed`) across settlements.
- Escalates encroachment when local `institutional_tribunal_rulings` show `land_boundary`
  disputes or `climate_year_states` shows monsoon erosion.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE boundary_inspections(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    surveyor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    marker_zone TEXT NOT NULL CHECK(marker_zone IN ('north_ridge','river_bank','south_gate','east_road','west_pass')),
    upkeep_spent INTEGER NOT NULL CHECK(upkeep_spent>=0),
    status TEXT NOT NULL CHECK(status IN ('intact','eroded','disputed'))
);
CREATE INDEX bi_by_site_yr ON boundary_inspections(settlement,year DESC,id DESC);
"""

ZONES = ('north_ridge', 'river_bank', 'south_gate', 'east_road', 'west_pass')


@dataclass(frozen=True)
class BoundaryCheck:
    """Compact summary of a settlement boundary inspection."""
    marker_zone: str
    status: str
    upkeep_spent: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_surveys(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_rulings = _has_table(db, 'institutional_tribunal_rulings')
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'boundary-survey', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        surveyor = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not surveyor:
            continue
        pid = surveyor[0]
        zone = ZONES[rng.randrange(len(ZONES))]
        disputed = False
        if has_rulings and db.execute(
            "SELECT 1 FROM institutional_tribunal_rulings WHERE settlement=? AND dispute_kind='land_boundary' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
        ).fetchone():
            disputed = True
        eroded = False
        if has_clim and db.execute(
            "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='monsoon'",
            (site_id, year),
        ).fetchone():
            eroded = True
        if disputed and rng.randrange(100) < 60:
            status = 'disputed'
            upkeep = 0
        elif eroded and rng.randrange(100) < 55:
            status = 'eroded'
            upkeep = 4 + rng.randrange(8)
        else:
            status = 'intact'
            upkeep = 2 + rng.randrange(6)
        db.execute(
            '''INSERT INTO boundary_inspections(settlement,surveyor,year,marker_zone,upkeep_spent,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, zone, upkeep, status),
        )


def step(world, year):
    if not rules.get(world.db, 'boundary-surveys-enabled'):
        return
    _step_surveys(world.db, year, world.seed)


def inspect(db, page=1):
    """Display territorial boundary marker inspections and status."""
    for bid, site_id, pid, yr, zone, upkeep, status in page_rows(
        db,
        '''SELECT id,settlement,surveyor,year,marker_zone,upkeep_spent,status
           FROM boundary_inspections ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Boundary #{bid} | site #{site_id} surveyor #{pid} yr {yr} | '
            f'{zone} upkeep={upkeep} ({status})'
        )
