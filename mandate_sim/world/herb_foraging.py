"""Wild spiritual herb patches with finite biomass, depletion, and slow regeneration.

Implements Sections 020, 023, and 099 of the Mandate of Eternity specification:
- Models renewable wild herb patches (`wild_herb_patches`) with explicit finite
  biomass stock (`stock_units<=max_units`).
- Caps annual foraging strictly by available stock and scales natural regrowth
  downward when local `ecological_pollution_sites.pollution_load` rises.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE wild_herb_patches(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    herb_kind TEXT NOT NULL CHECK(herb_kind IN ('silverleaf','red_reed','cloud_moss','frost_root','dawn_petal')),
    max_units INTEGER NOT NULL CHECK(max_units>0),
    stock_units INTEGER NOT NULL CHECK(stock_units>=0 AND stock_units<=max_units),
    status TEXT NOT NULL CHECK(status IN ('thriving','grazed','depleted')),
    updated_year INTEGER NOT NULL,
    UNIQUE(settlement,herb_kind)
);
CREATE TABLE herb_forage_logs(
    id INTEGER PRIMARY KEY,
    patch INTEGER NOT NULL REFERENCES wild_herb_patches(id),
    year INTEGER NOT NULL,
    harvested_units INTEGER NOT NULL CHECK(harvested_units>=0),
    regrown_units INTEGER NOT NULL CHECK(regrown_units>=0),
    stock_after INTEGER NOT NULL CHECK(stock_after>=0)
);
CREATE INDEX whp_by_status ON wild_herb_patches(status,stock_units);
CREATE INDEX hfl_by_patch_yr ON herb_forage_logs(patch,year DESC,id DESC);
"""

HERBS = ('silverleaf', 'red_reed', 'cloud_moss', 'frost_root', 'dawn_petal')


@dataclass(frozen=True)
class PatchPulse:
    """Compact outcome summary for a patch's annual forage/regrowth cycle."""
    harvested: int
    regrown: int
    stock_after: int


def _status_for(stock, max_u):
    if stock <= max_u // 6:
        return 'depleted'
    if stock <= (max_u * 6) // 10:
        return 'grazed'
    return 'thriving'


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seed_patches(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        rng = rng_for(seed, 'herb-patch-seed', site_id)
        for idx in range(2):
            herb = HERBS[(rng.randrange(len(HERBS)) + idx) % len(HERBS)]
            cap = 20 + rng.randrange(21)
            db.execute(
                '''INSERT OR IGNORE INTO wild_herb_patches
                   (settlement,herb_kind,max_units,stock_units,status,updated_year)
                   VALUES(?,?,?,?,'thriving',?)''',
                (site_id, herb, cap, cap, year),
            )


def _step_patches(db, year, seed):
    rows = db.execute(
        'SELECT id,settlement,max_units,stock_units FROM wild_herb_patches ORDER BY id LIMIT 48'
    ).fetchall()
    has_poll = _has_table(db, 'ecological_pollution_sites')
    for pid, site_id, max_u, stock in rows:
        rng = rng_for(seed, 'herb-forage', pid, year)
        want = 2 + rng.randrange(7)
        harvested = min(stock, want)
        rem = stock - harvested
        regen_base = 4 + (max_u // 12)
        if has_poll:
            prow = db.execute(
                'SELECT pollution_load FROM ecological_pollution_sites WHERE settlement=?',
                (site_id,),
            ).fetchone()
            if prow and prow[0] >= 30:
                regen_base = max(1, regen_base // 2)
        after = min(max_u, rem + regen_base)
        regrown = after - rem
        db.execute(
            '''UPDATE wild_herb_patches
               SET stock_units=?,status=?,updated_year=? WHERE id=?''',
            (after, _status_for(after, max_u), year, pid),
        )
        db.execute(
            '''INSERT INTO herb_forage_logs(patch,year,harvested_units,regrown_units,stock_after)
               VALUES(?,?,?,?,?)''',
            (pid, year, harvested, regrown, after),
        )


def step(world, year):
    if not rules.get(world.db, 'herb-foraging-enabled'):
        return
    _seed_patches(world.db, year, world.seed)
    _step_patches(world.db, year, world.seed)


def inspect(db, page=1):
    """Display wild spiritual herb patches, finite stock, and depletion status."""
    for pid, site_id, herb, stock, max_u, status, yr in page_rows(
        db,
        '''SELECT id,settlement,herb_kind,stock_units,max_units,status,updated_year
           FROM wild_herb_patches ORDER BY status='depleted' DESC,id''',
        (),
        page,
    ):
        print(
            f'Patch #{pid} | site #{site_id} | {herb:10s} | '
            f'{stock}/{max_u} | {status} (yr {yr})'
        )
