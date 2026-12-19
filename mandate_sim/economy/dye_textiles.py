"""Artisan dye, textile, and protective robe batch production ledgers.

Implements Sections 021, 058, and 105 of the Mandate of Eternity specification:
- Records finite `textile_batches` (`robe`, `banner`, `cloth_bolt`, `ward_lining`)
  produced by local weavers with quality grades (`court`, `standard`, `coarse`)
  and explicit dye tint provenance.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE textile_batches(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    weaver INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    item_kind TEXT NOT NULL CHECK(item_kind IN ('robe','banner','cloth_bolt','ward_lining')),
    dye_tint TEXT NOT NULL CHECK(dye_tint IN ('indigo','vermilion','ochre','jade','unbleached')),
    units_made INTEGER NOT NULL CHECK(units_made>0),
    quality_grade TEXT NOT NULL CHECK(quality_grade IN ('court','standard','coarse'))
);
CREATE INDEX tb_by_site_yr ON textile_batches(settlement,year DESC,id DESC);
"""

ITEMS = ('robe', 'banner', 'cloth_bolt', 'ward_lining')
TINTS = ('indigo', 'vermilion', 'ochre', 'jade', 'unbleached')


@dataclass(frozen=True)
class TextileBatch:
    """Compact summary of a woven textile batch."""
    item_kind: str
    grade: str
    units: int


def _step_textiles(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        rng = rng_for(seed, 'textile-batch', site_id, year)
        if rng.randrange(100) >= 28:
            continue
        weaver = db.execute(
            'SELECT id,comprehension FROM people WHERE home=? AND death IS NULL ORDER BY id DESC LIMIT 1',
            (site_id,),
        ).fetchone()
        if not weaver:
            continue
        pid, comp = weaver
        item = ITEMS[rng.randrange(len(ITEMS))]
        tint = TINTS[rng.randrange(len(TINTS))]
        units = 2 + rng.randrange(6)
        score = (comp // 2) + rng.randrange(50)
        if score >= 78:
            grade = 'court'
        elif score >= 45:
            grade = 'standard'
        else:
            grade = 'coarse'
        db.execute(
            '''INSERT INTO textile_batches(settlement,weaver,year,item_kind,dye_tint,units_made,quality_grade)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, pid, year, item, tint, units, grade),
        )


def step(world, year):
    if not rules.get(world.db, 'dye-textiles-enabled'):
        return
    _step_textiles(world.db, year, world.seed)


def inspect(db, page=1):
    """Display artisan textile, dye, and robe batches."""
    for tid, site_id, wid, yr, item, tint, units, grade in page_rows(
        db,
        '''SELECT id,settlement,weaver,year,item_kind,dye_tint,units_made,quality_grade
           FROM textile_batches ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Textile #{tid} | site #{site_id} weaver #{wid} yr {yr} | '
            f'{units}x {tint} {item} ({grade})'
        )
