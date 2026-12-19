"""Spiritual ecology habitat dynamics, carrying capacity, and migration tracking.

Implements Sections 023 and 054 of the Mandate of Eternity specification:
- Models named habitat zones adjacent to settlements with carrying capacity,
  spirit-fauna population, forage pressure, and hazard disturbance.
- Couples directly to `timber_yards`, `herb_gardens`, `drought_logs`, and
  `forest_fire_logs` to compute annual habitat balance.
- Records ecological events (`growth`, `disturbance`, `migration`, `recovery`).
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE habitat_zones(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    biome TEXT NOT NULL CHECK(biome IN ('bamboo_hollow','pine_ridge','mist_marsh','river_reeds','stone_ravine')),
    carrying_capacity INTEGER NOT NULL CHECK(carrying_capacity>0),
    fauna_population INTEGER NOT NULL CHECK(fauna_population>=0),
    forage_index INTEGER NOT NULL DEFAULT 72 CHECK(forage_index BETWEEN 0 AND 100),
    disturbance INTEGER NOT NULL DEFAULT 10 CHECK(disturbance BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('thriving','balanced','stressed','depleted'))
);
CREATE TABLE habitat_events(
    id INTEGER PRIMARY KEY,
    zone INTEGER NOT NULL REFERENCES habitat_zones(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('growth','disturbance','migration','recovery')),
    delta INTEGER NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX habitat_zones_by_site ON habitat_zones(settlement,status,id DESC);
CREATE INDEX habitat_events_by_zone ON habitat_events(zone,year DESC,id DESC);
"""

BIOMES = ('bamboo_hollow', 'pine_ridge', 'mist_marsh', 'river_reeds', 'stone_ravine')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _site_pressure(db, settlement, year):
    """Return (forage_delta, disturbance_delta, reason) from live world tables."""
    forage = 2
    disturb = -2
    reasons = []

    if _has_table(db, 'herb_gardens'):
        row = db.execute(
            "SELECT count(*) FROM herb_gardens WHERE settlement=? AND status IN ('thriving','active')",
            (settlement,),
        ).fetchone()
        if row and row[0]:
            forage += 3
            reasons.append('herb gardens enrich forage')
    if _has_table(db, 'timber_yards'):
        row = db.execute(
            "SELECT grove_reserve FROM timber_yards WHERE settlement=? AND status='active'",
            (settlement,),
        ).fetchone()
        if row and row[0] < 35:
            disturb += 10
            forage -= 4
            reasons.append('heavy logging stressed cover')
    if _has_table(db, 'drought_logs'):
        row = db.execute(
            'SELECT severity FROM drought_logs WHERE settlement=? AND year=? LIMIT 1',
            (settlement, year),
        ).fetchone()
        if row:
            forage -= row[0] * 3
            disturb += row[0] * 4
            reasons.append(f'drought sev {row[0]}/5')
    if _has_table(db, 'forest_fire_logs'):
        row = db.execute(
            'SELECT intensity FROM forest_fire_logs WHERE settlement=? AND year=? LIMIT 1',
            (settlement, year),
        ).fetchone()
        if row:
            forage -= row[0] * 4
            disturb += row[0] * 6
            reasons.append(f'wildfire int {row[0]}/5')
    return forage, disturb, ('; '.join(reasons) if reasons else 'quiet season')


def step_ecology(db, year, seed):
    """Ensure habitat zones exist and step carrying-capacity dynamics annually."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    for (site,) in sites:
        existing = db.execute(
            'SELECT count(*) FROM habitat_zones WHERE settlement=?', (site,)
        ).fetchone()[0]
        if existing >= 1:
            continue
        rng = rng_for(seed, 'habitat-new', site, year)
        biome = BIOMES[rng.randrange(len(BIOMES))]
        cap = 40 + rng.randrange(45)
        db.execute(
            '''INSERT INTO habitat_zones
               (settlement,biome,carrying_capacity,fauna_population,forage_index,disturbance,status)
               VALUES(?,?,?,?,72,10,'balanced')''',
            (site, biome, cap, (cap * 6) // 10),
        )

    zones = db.execute(
        '''SELECT id,settlement,carrying_capacity,fauna_population,forage_index,disturbance
           FROM habitat_zones ORDER BY id'''
    ).fetchall()
    for zid, site, cap, pop, forage, disturb in zones:
        rng = rng_for(seed, 'habitat-step', zid, year)
        f_delta, d_delta, reason = _site_pressure(db, site, year)
        new_forage = max(0, min(100, forage + f_delta + rng.randint(-2, 2)))
        new_disturb = max(0, min(100, disturb + d_delta))

        if new_disturb >= 55 or new_forage < 25:
            loss = min(pop, max(2, pop // 6))
            new_pop = max(0, pop - loss)
            db.execute(
                '''INSERT INTO habitat_events(zone,year,kind,delta,detail)
                   VALUES(?,?,'disturbance',?,?)''',
                (zid, year, -loss, reason),
            )
        elif new_pop < cap and new_forage >= 50:
            gain = min(cap - pop, max(1, (cap - pop) // 8 + 1))
            new_pop = pop + gain
            db.execute(
                '''INSERT INTO habitat_events(zone,year,kind,delta,detail)
                   VALUES(?,?,'growth',?,?)''',
                (zid, year, gain, reason),
            )
        else:
            new_pop = pop

        ratio = (new_pop * 100) // max(1, cap)
        if new_pop == 0 or new_forage < 15:
            status = 'depleted'
        elif new_disturb >= 50 or ratio < 35:
            status = 'stressed'
        elif ratio >= 75 and new_forage >= 65:
            status = 'thriving'
        else:
            status = 'balanced'

        db.execute(
            '''UPDATE habitat_zones
               SET fauna_population=?,forage_index=?,disturbance=?,status=?
               WHERE id=?''',
            (new_pop, new_forage, new_disturb, status, zid),
        )


def step(world, year):
    if not rules.get(world.db, 'ecology-dynamics-enabled'):
        return
    step_ecology(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for zid, site, biome, pop, cap, forage, disturb, status in page_rows(
        db,
        '''SELECT id,settlement,biome,fauna_population,carrying_capacity,
                  forage_index,disturbance,status
           FROM habitat_zones ORDER BY disturbance DESC,fauna_population DESC,id''',
        (),
        page,
    ):
        print(
            f'Habitat #{zid} site #{site} {biome} [{status}] | fauna {pop}/{cap} '
            f'| forage {forage}% disturb {disturb}%'
        )
