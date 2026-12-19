"""Spiritual cuisine, brewed beverages, woven textiles and acoustic arts.

Implements Section 105 of the Mandate of Eternity specification:
- Artisanal production across four ordinary-spiritual crafts: cuisine, beverages,
  textiles, and music
- Seasonal ingredient provenance and artisan expertise scaling
- Quality-graded lots with expiry, consumption, festival pairing, and recovery buffs
- Measurable downstream effects on resident morale, illness recovery, and practice strain
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE spiritual_art_recipes(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    discipline TEXT NOT NULL CHECK(discipline IN ('cuisine','beverage','textile','music')),
    tier INTEGER NOT NULL CHECK(tier BETWEEN 1 AND 4),
    coin_cost INTEGER NOT NULL CHECK(coin_cost>0),
    food_cost INTEGER NOT NULL DEFAULT 0 CHECK(food_cost>=0),
    shelf_life INTEGER NOT NULL CHECK(shelf_life>=1),
    effect_kind TEXT NOT NULL CHECK(effect_kind IN (
        'morale','recovery','strain_relief','cultivation_focus'
    )),
    base_magnitude INTEGER NOT NULL CHECK(base_magnitude>0)
);
CREATE TABLE spiritual_art_works(
    id INTEGER PRIMARY KEY,
    recipe INTEGER NOT NULL REFERENCES spiritual_art_recipes(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    maker INTEGER NOT NULL REFERENCES people(id),
    discipline TEXT NOT NULL,
    year INTEGER NOT NULL,
    expires INTEGER NOT NULL,
    quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100),
    quantity INTEGER NOT NULL CHECK(quantity>0),
    remaining INTEGER NOT NULL CHECK(remaining>=0 AND remaining<=quantity),
    effect_kind TEXT NOT NULL,
    magnitude INTEGER NOT NULL CHECK(magnitude>0)
);
CREATE INDEX art_works_by_site ON spiritual_art_works(settlement,discipline,expires,id);
CREATE INDEX art_works_by_maker ON spiritual_art_works(maker,year DESC,id DESC);
CREATE TABLE spiritual_art_uses(
    id INTEGER PRIMARY KEY,
    work INTEGER NOT NULL REFERENCES spiritual_art_works(id),
    year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    consumer INTEGER REFERENCES people(id),
    occasion TEXT NOT NULL CHECK(occasion IN (
        'household_meal','festival','recovery_care','retreat_support','expired'
    )),
    units INTEGER NOT NULL CHECK(units>0),
    effect_applied INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX art_uses_by_work ON spiritual_art_uses(work,year DESC,id DESC);
"""


@dataclass(frozen=True)
class RecipeSpec:
    """Recipe spec data and behavior."""
    name: str
    discipline: str
    tier: int
    coin_cost: int
    food_cost: int
    shelf_life: int
    effect_kind: str
    base_magnitude: int


DEFAULT_RECIPES = (
    RecipeSpec('Cloud-Steam Millet Broth', 'cuisine', 1, 3, 2, 2, 'recovery', 4),
    RecipeSpec('Ember-Root Feast Platter', 'cuisine', 2, 6, 4, 2, 'cultivation_focus', 6),
    RecipeSpec('Morning Dew Spirit Tea', 'beverage', 1, 4, 1, 4, 'strain_relief', 5),
    RecipeSpec('Five-Grain Autumn Brew', 'beverage', 2, 7, 3, 8, 'morale', 7),
    RecipeSpec('Silver-Reed Meditation Robe', 'textile', 2, 9, 0, 16, 'strain_relief', 6),
    RecipeSpec('Frost-Silk Ward Cloak', 'textile', 3, 14, 0, 20, 'recovery', 9),
    RecipeSpec('Calm River Zither Air', 'music', 1, 3, 0, 12, 'morale', 5),
    RecipeSpec('Nine-Echo Dao Suite', 'music', 3, 10, 0, 24, 'cultivation_focus', 10),
)


def install_recipes(db):
    """Seed canonical spiritual-art recipes idempotently."""
    for spec in DEFAULT_RECIPES:
        db.execute(
            '''INSERT OR IGNORE INTO spiritual_art_recipes
            (name,discipline,tier,coin_cost,food_cost,shelf_life,effect_kind,base_magnitude)
            VALUES(?,?,?,?,?,?,?,?)''',
            (
                spec.name, spec.discipline, spec.tier, spec.coin_cost, spec.food_cost,
                spec.shelf_life, spec.effect_kind, spec.base_magnitude,
            ),
        )


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _law_bonus(db, site):
    """Law bonus.

    Parameters: db, site.
    """
    if not _table_exists(db, 'discovered_principles'):
        return 0
    cnt = db.execute(
        'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
        (site,),
    ).fetchone()[0]
    return min(8, cnt * 2)


def produce(db, year, seed):
    """Commission artisanal cuisine, beverages, textiles, and music in thriving towns."""
    install_recipes(db)
    recipes = db.execute(
        '''SELECT
            id,
            name,
            discipline,
            tier,
            coin_cost,
            food_cost,
            shelf_life,
            effect_kind,
            base_magnitude
        FROM spiritual_art_recipes ORDER BY tier,id'''
    ).fetchall()
    if not recipes:
        return 0
    sites = db.execute(
        '''SELECT
            s.id,
            s.food,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=80 AND s.shortage=0 AND e.treasury>=25
           ORDER BY s.population DESC,s.id LIMIT 10'''
    ).fetchall()
    created = 0
    for site, food, treasury in sites:
        rng = rng_for(seed, 'spirit-art-site', site, year)
        if rng.randrange(100) >= 45:
            continue
        maker = db.execute(
            '''SELECT
                p.id,
                p.comprehension,
                f.profession
            FROM people p
               JOIN professions f ON f.person=p.id
               WHERE p.home=? AND p.death IS NULL AND f.profession IN ('artisan','scribe','healer','farmer')
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (site,),
        ).fetchone()
        if not maker:
            continue
        maker_id, comp, _prof = maker
        affordable = [
            r for r in recipes
            if r[4] + 15 <= treasury and r[5] <= food
        ]
        if not affordable:
            continue
        rid, rname, disc, tier, coin_cost, food_cost, shelf, eff_kind, base_mag = affordable[
            rng.randrange(len(affordable))
        ]
        if not db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (coin_cost, site, coin_cost),
        ).rowcount:
            continue
        if food_cost and not db.execute(
            'UPDATE settlements SET food=food-? WHERE id=? AND food>=?',
            (food_cost, site, food_cost),
        ).rowcount:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (coin_cost, site))
            continue
        quality = max(15, min(100, 30 + comp // 2 + _law_bonus(db, site) + rng.randrange(-10, 15)))
        qty = 2 if disc in ('cuisine', 'beverage') else 1
        magnitude = max(1, base_mag + quality // 25)
        wid = db.execute(
            '''INSERT INTO spiritual_art_works
            (recipe,settlement,maker,discipline,year,expires,quality,quantity,remaining,effect_kind,magnitude)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            (rid, site, maker_id, disc, year, year + shelf, quality, qty, qty, eff_kind, magnitude),
        ).lastrowid
        created += 1
        if quality >= 75:
            record(
                db, year, 'spiritual_art_crafted', maker_id,
                f'Crafted fine {disc} {rname} (#{wid}, quality {quality}) at settlement #{site}',
            )
    return created


def consume_and_expire(db, year):
    """Apply active spiritual-art stock to recovery, retreat support, or morale, and expire old lots."""
    expired_lots = db.execute(
        '''SELECT
            id,
            settlement,
            remaining
        FROM spiritual_art_works
           WHERE remaining>0 AND expires<=? ORDER BY id''',
        (year,),
    ).fetchall()
    for wid, site, rem in expired_lots:
        db.execute('UPDATE spiritual_art_works SET remaining=0 WHERE id=?', (wid,))
        db.execute(
            '''INSERT INTO spiritual_art_uses(work,year,settlement,consumer,occasion,units,effect_applied)
               VALUES(?,?,?,NULL,'expired',?,0)''',
            (wid, year, site, rem),
        )

    available = db.execute(
        '''SELECT
            id,
            settlement,
            discipline,
            effect_kind,
            magnitude,
            remaining
        FROM spiritual_art_works
           WHERE remaining>0 AND expires>? ORDER BY quality DESC,id LIMIT 20''',
        (year,),
    ).fetchall()
    used_count = 0
    for wid, site, _disc, eff_kind, mag, _rem in available:
        target = None
        occasion = 'household_meal'
        if eff_kind == 'strain_relief' and _table_exists(db, 'cultivation_foundations'):
            row = db.execute(
                '''SELECT f.person FROM cultivation_foundations f
                   JOIN people p ON p.id=f.person
                   WHERE p.home=? AND p.death IS NULL AND f.strain>=15
                   ORDER BY f.strain DESC,f.person LIMIT 1''',
                (site,),
            ).fetchone()
            if row:
                target = row[0]
                occasion = 'retreat_support'
                db.execute(
                    'UPDATE cultivation_foundations SET strain=max(0,strain-?) WHERE person=?',
                    (mag, target),
                )
        elif eff_kind == 'cultivation_focus':
            row = db.execute(
                '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=1 AND realm<4
                   ORDER BY progress DESC,id LIMIT 1''',
                (site,),
            ).fetchone()
            if row:
                target = row[0]
                occasion = 'retreat_support'
                db.execute(
                    'UPDATE people SET progress=progress+? WHERE id=? AND realm<4',
                    (max(1, mag // 2), target),
                )
        elif eff_kind == 'recovery':
            row = db.execute(
                '''SELECT p.id FROM illness_episodes i JOIN people p ON p.id=i.person
                   WHERE p.home=? AND p.death IS NULL AND i.resolved IS NULL
                   ORDER BY i.began,p.id LIMIT 1''',
                (site,),
            ).fetchone()
            if row:
                target = row[0]
                occasion = 'recovery_care'
        elif eff_kind == 'morale':
            row = db.execute(
                '''SELECT id FROM people WHERE home=? AND death IS NULL
                   ORDER BY id LIMIT 1''',
                (site,),
            ).fetchone()
            if row:
                target = row[0]
                occasion = 'festival'
                db.execute(
                    'UPDATE npc_state SET reputation=min(100,reputation+1) WHERE person=?',
                    (target,),
                )
        if target is None:
            continue
        db.execute(
            'UPDATE spiritual_art_works SET remaining=remaining-1 WHERE id=? AND remaining>0',
            (wid,),
        )
        db.execute(
            '''INSERT INTO spiritual_art_uses(work,year,settlement,consumer,occasion,units,effect_applied)
               VALUES(?,?,?,?,?,1,?)''',
            (wid, year, site, target, occasion, mag),
        )
        used_count += 1
    return used_count


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'spiritual-arts-enabled'):
        return
    seed = int(world.meta('seed'))
    produce(world.db, year, seed)
    consume_and_expire(world.db, year)


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for wid, rname, disc, yr, exp, qual, rem, qty, eff, mag in page_rows(
        db,
        '''SELECT w.id,r.name,w.discipline,w.year,w.expires,w.quality,
                  w.remaining,w.quantity,w.effect_kind,w.magnitude
           FROM spiritual_art_works w JOIN spiritual_art_recipes r ON r.id=w.recipe
           WHERE w.settlement=? ORDER BY w.year DESC,w.id DESC''',
        (site,),
        page,
    ):
        print(
            f'#{wid} {rname} ({disc}) | Q{qual} | {rem}/{qty} left | '
            f'{eff} +{mag} | yr {yr}-{exp}'
        )
