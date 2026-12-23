"""Botanical and mineral dye pigment harvests supporting textile craft chains.

Implements Sections 020, 058, and 105 of the Mandate of Eternity specification:
- Logs `dye_harvest_logs` recording pigment harvests (`indigo_leaf`,
  `madder_root`, `ochre_clay`, `cinnabar_dust`), integer yield units, and
  supply status (`ample`, `tight`, `exhausted`).
- Degrades yield when local `wild_herb_patches` are depleted or
  `climate_year_states` shows drought.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE dye_harvest_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    gatherer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    pigment_kind TEXT NOT NULL CHECK(pigment_kind IN ('indigo_leaf','madder_root','ochre_clay','cinnabar_dust')),
    units_gathered INTEGER NOT NULL CHECK(units_gathered>=0),
    supply_state TEXT NOT NULL CHECK(supply_state IN ('ample','tight','exhausted'))
);
CREATE INDEX dhl_by_site_yr ON dye_harvest_logs(settlement,year DESC,id DESC);
"""

PIGMENTS = ('indigo_leaf', 'madder_root', 'ochre_clay', 'cinnabar_dust')


@dataclass(frozen=True)
class DyeHarvestEntry:
    """Compact summary of an annual dye pigment harvest."""
    pigment_kind: str
    units_gathered: int
    supply_state: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_dye_harvests(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_herbs = _has_table(db, 'wild_herb_patches')
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'dye-harvest', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        gath = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('farmer','artisan')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not gath:
            continue
        pid = gath[0]
        pigment = PIGMENTS[rng.randrange(len(PIGMENTS))]
        depleted = bool(
            has_herbs
            and db.execute(
                "SELECT 1 FROM wild_herb_patches WHERE settlement=? AND status='depleted' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        drought = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='drought'",
                (site_id, year),
            ).fetchone()
        )
        if depleted:
            state = 'exhausted'
            units = 0
        elif drought:
            state = 'tight'
            units = 3 + rng.randrange(6)
        else:
            state = 'ample'
            units = 9 + rng.randrange(14)
        db.execute(
            '''INSERT INTO dye_harvest_logs(settlement,gatherer,year,pigment_kind,units_gathered,supply_state)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, pigment, units, state),
        )


def step(world, year):
    if not rules.get(world.db, 'dye-harvests-enabled'):
        return
    _step_dye_harvests(world.db, year, world.seed)


def inspect(db, page=1):
    """Display dye pigment harvests and supply states."""
    for hid, site_id, pid, yr, pig, units, state in page_rows(
        db,
        '''SELECT id,settlement,gatherer,year,pigment_kind,units_gathered,supply_state
           FROM dye_harvest_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'DyeHarvest #{hid} | site #{site_id} gatherer #{pid} yr {yr} | '
            f'{units}x {pig} ({state})'
        )
