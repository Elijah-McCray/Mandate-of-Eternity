"""Spirit-grain cuisine, tea blend, and journey ration batch production.

Implements Sections 021, 058, and 105 of the Mandate of Eternity specification:
- Records finite `cuisine_batches` (`tea_blend`, `spirit_broth`, `journey_ration`,
  `banquet_course`) prepared by local cooks.
- Responds to real local `granary_reserves` and `wild_herb_patches` availability
  so scarcity directly lowers quality grades (`imperial`, `fine`, `plain`) and
  yields.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE cuisine_batches(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    cook INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    dish_kind TEXT NOT NULL CHECK(dish_kind IN ('tea_blend','spirit_broth','journey_ration','banquet_course')),
    ingredient_state TEXT NOT NULL CHECK(ingredient_state IN ('abundant','normal','scarce')),
    portions_made INTEGER NOT NULL CHECK(portions_made>0),
    quality_grade TEXT NOT NULL CHECK(quality_grade IN ('imperial','fine','plain')),
    shelf_years INTEGER NOT NULL CHECK(shelf_years>=1)
);
CREATE INDEX cb_by_site_yr ON cuisine_batches(settlement,year DESC,id DESC);
"""

DISHES = ('tea_blend', 'spirit_broth', 'journey_ration', 'banquet_course')
SHELF = {'tea_blend': 2, 'spirit_broth': 1, 'journey_ration': 4, 'banquet_course': 1}


@dataclass(frozen=True)
class CuisineBatch:
    """Compact summary of a prepared culinary batch."""
    dish_kind: str
    grade: str
    portions: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _ingredient_state(db, site_id, has_granary, has_herbs):
    granary=None
    herbs=None
    if has_granary:
        granary=db.execute("SELECT status,stock_units FROM granary_reserves WHERE settlement=?",(site_id,)).fetchone()
    if has_herbs:
        herbs=db.execute("""SELECT count(*),sum(stock_units),sum(max_units) FROM wild_herb_patches
            WHERE settlement=?""",(site_id,)).fetchone()
    if granary and (granary[0] in ('empty','low') or granary[1]<=0):
        return 'scarce'
    if herbs and herbs[0] and (herbs[1] or 0)<=0:
        return 'scarce'
    if granary and granary[0] in ('full','adequate') and herbs and herbs[0] and 2*herbs[1]>=herbs[2]:
        return 'abundant'
    return 'normal'


def _step_cuisine(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_granary = _has_table(db, 'granary_reserves')
    has_herbs = _has_table(db, 'wild_herb_patches')
    for (site_id,) in sites:
        rng = rng_for(seed, 'cuisine-batch', site_id, year)
        if rng.randrange(100) >= 30:
            continue
        cook = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not cook:
            continue
        pid, comp = cook
        dish = DISHES[rng.randrange(len(DISHES))]
        ing = _ingredient_state(db, site_id, has_granary, has_herbs)
        base_portions = 4 + rng.randrange(8)
        if ing == 'scarce':
            portions = max(1, base_portions // 2)
            bonus = -18
        elif ing == 'abundant':
            portions = base_portions + 3
            bonus = 10
        else:
            portions = base_portions
            bonus = 0
        # Culinary output requires real edible stock. Tea and spiritual broth
        # also consume a locally held herb unit per portion, never public reserves.
        from mandate_sim.economy import workshops
        available = db.execute('SELECT max(0,food-population/10) FROM settlements WHERE id=? AND shortage=0',(site_id,)).fetchone()
        portions = min(portions, available[0] if available else 0)
        if dish in ('tea_blend','spirit_broth'):
            herb = db.execute("SELECT units FROM craft_stock WHERE settlement=? AND product='herbs'",(site_id,)).fetchone()
            portions = min(portions, herb[0] if herb else 0)
        if not portions or db.execute('SELECT 1 FROM cuisine_batch_inputs x JOIN cuisine_batches b ON b.id=x.batch WHERE b.settlement=? AND b.year=?',(site_id,year)).fetchone():
            continue
        if dish in ('tea_blend','spirit_broth') and not workshops.adjust(db,site_id,'herbs',-portions):
            continue
        db.execute('UPDATE settlements SET food=food-? WHERE id=?',(portions,site_id))
        score = (comp // 2) + bonus + rng.randrange(45)
        if score >= 76:
            grade = 'imperial'
        elif score >= 44:
            grade = 'fine'
        else:
            grade = 'plain'
        batch = db.execute(
            '''INSERT INTO cuisine_batches(settlement,cook,year,dish_kind,ingredient_state,portions_made,quality_grade,shelf_years)
               VALUES(?,?,?,?,?,?,?,?)''',
            (site_id, pid, year, dish, ing, portions, grade, SHELF[dish]),
        ).lastrowid
        db.execute('INSERT INTO cuisine_batch_inputs VALUES(?,?,?)',(batch,'food',portions))
        if dish in ('tea_blend','spirit_broth'):
            db.execute('INSERT INTO cuisine_batch_inputs VALUES(?,?,?)',(batch,'herbs',portions))


def step(world, year):
    if not rules.get(world.db, 'cuisine-batches-enabled'):
        return
    _step_cuisine(world.db, year, world.seed)


def inspect(db, page=1):
    """Display spirit-grain cuisine, tea blend, and ration batches."""
    for cid, site_id, pid, yr, dish, ing, portions, grade, shelf in page_rows(
        db,
        '''SELECT id,settlement,cook,year,dish_kind,ingredient_state,portions_made,quality_grade,shelf_years
           FROM cuisine_batches ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Cuisine #{cid} | site #{site_id} cook #{pid} yr {yr} | '
            f'{portions}x {dish} ({grade}, {ing}, shelf {shelf}y)'
        )
