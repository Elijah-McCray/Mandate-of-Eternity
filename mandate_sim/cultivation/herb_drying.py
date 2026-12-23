"""Medicinal herb drying, curing sheds, and monsoon spoilage loss ledgers.

Implements Sections 020, 055, and 095 of the Mandate of Eternity specification:
- Logs `herb_curing_logs` recording bundles dried, cured yield, and curing
  status (`cured`, `damp_loss`, `scorched`).
- Reduces output when local `wild_herb_patches` are depleted or
  `climate_year_states` records monsoon humidity.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE herb_curing_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    herbalist INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    bundles_in INTEGER NOT NULL CHECK(bundles_in>=1),
    bundles_cured INTEGER NOT NULL CHECK(bundles_cured>=0),
    status TEXT NOT NULL CHECK(status IN ('cured','damp_loss','scorched'))
);
CREATE INDEX hcl_by_site_yr ON herb_curing_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class HerbCuringEntry:
    """Compact summary of an annual herb curing batch."""
    bundles_in: int
    bundles_cured: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_curing(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_herbs = _has_table(db, 'wild_herb_patches')
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'herb-curing', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        herb = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('farmer','healer')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not herb:
            continue
        pid, comp = herb
        depleted = bool(
            has_herbs
            and db.execute(
                "SELECT 1 FROM wild_herb_patches WHERE settlement=? AND status='depleted' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        monsoon = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='monsoon'",
                (site_id, year),
            ).fetchone()
        )
        bundles_in = (3 + rng.randrange(5)) if depleted else (8 + rng.randrange(14))
        roll = rng.randrange(100) + min(12, comp // 8)
        if monsoon and roll < 42:
            status = 'damp_loss'
            cured = max(0, bundles_in // 2)
        elif roll < 16:
            status = 'scorched'
            cured = max(0, bundles_in // 3)
        else:
            status = 'cured'
            cured = bundles_in
        db.execute(
            '''INSERT INTO herb_curing_logs(settlement,herbalist,year,bundles_in,bundles_cured,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, bundles_in, cured, status),
        )


def step(world, year):
    if not rules.get(world.db, 'herb-drying-enabled'):
        return
    _step_curing(world.db, year, world.seed)


def inspect(db, page=1):
    """Display medicinal herb drying and curing batch logs."""
    for cid, site_id, pid, yr, b_in, b_out, status in page_rows(
        db,
        '''SELECT id,settlement,herbalist,year,bundles_in,bundles_cured,status
           FROM herb_curing_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'HerbCure #{cid} | site #{site_id} herb #{pid} yr {yr} | '
            f'{b_in}->{b_out} ({status})'
        )
