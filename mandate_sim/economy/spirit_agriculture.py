"""Spiritual agriculture terraces, soil-qi stewardship and fallow rotation.

Implements Section 099 of the Mandate of Eternity specification:
- Dedicated spirit-grain and medicinal-crop terrace plots per settlement
- Soil-qi depletion, fallow recovery cycles and irrigation care
- Seasonal harvests contributing to settlement food reserves and seed banking
- Stewardship records distinguishing tended vs depleted terraces
- Paginated observer inspection for plots and seasonal yields
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE spirit_terraces(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    crop TEXT NOT NULL CHECK(crop IN (
        'spirit_millet','jade_rice','silver_wheat','cloud_tea','amber_root'
    )),
    tier INTEGER NOT NULL CHECK(tier BETWEEN 1 AND 3),
    soil_qi INTEGER NOT NULL CHECK(soil_qi BETWEEN 0 AND 100),
    moisture INTEGER NOT NULL CHECK(moisture BETWEEN 0 AND 100),
    fallow INTEGER NOT NULL DEFAULT 0 CHECK(fallow IN (0,1)),
    seed_bank INTEGER NOT NULL DEFAULT 10 CHECK(seed_bank>=0),
    steward INTEGER REFERENCES people(id),
    created_year INTEGER NOT NULL
);
CREATE INDEX terraces_by_site ON spirit_terraces(settlement,crop,id);
CREATE TABLE terrace_harvests(
    terrace INTEGER NOT NULL REFERENCES spirit_terraces(id),
    year INTEGER NOT NULL,
    crop TEXT NOT NULL,
    yield_units INTEGER NOT NULL CHECK(yield_units>=0),
    soil_qi_after INTEGER NOT NULL,
    was_fallow INTEGER NOT NULL CHECK(was_fallow IN (0,1)),
    quality INTEGER NOT NULL CHECK(quality BETWEEN 0 AND 100),
    PRIMARY KEY(terrace,year)
);
"""

CROPS = ('spirit_millet', 'jade_rice', 'silver_wheat', 'cloud_tea', 'amber_root')


def establish_terraces(db, year, seed):
    """Establish spirit-crop terraces in fertile settlements with available farmers."""
    sites = db.execute(
        '''SELECT
            id,
            qi,
            fertility
        FROM settlements
           WHERE population>=60 AND fertility>=45
             AND (SELECT count(*) FROM spirit_terraces t WHERE t.settlement=settlements.id)<3
           ORDER BY qi+fertility DESC,id LIMIT 8'''
    ).fetchall()
    created = 0
    for site, qi, fert in sites:
        rng = rng_for(seed, 'terrace-new', site, year)
        if rng.randrange(100) >= 22:
            continue
        steward = db.execute(
            '''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
               WHERE p.home=? AND p.death IS NULL AND f.profession='farmer'
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (site,),
        ).fetchone()
        crop = CROPS[rng.randrange(len(CROPS))]
        tier = max(1, min(3, 1 + qi // 35))
        soil_qi = max(35, min(95, (qi + fert) // 2))
        tid = db.execute(
            '''INSERT INTO spirit_terraces
            (settlement,crop,tier,soil_qi,moisture,fallow,seed_bank,steward,created_year)
            VALUES(?,?,?,?,55,0,12,?,?)''',
            (site, crop, tier, soil_qi, steward[0] if steward else None, year),
        ).lastrowid
        record(db, year, 'spirit_terrace_opened', steward[0] if steward else None,
               f'Established {crop} terrace #{tid} (tier {tier}) at settlement #{site}')
        created += 1
    return created


def tend_and_harvest(db, year, seed):
    """Run seasonal fallow rotation, soil-qi recovery/depletion, and harvests."""
    rows = db.execute(
        '''SELECT
            t.id,
            t.settlement,
            t.crop,
            t.tier,
            t.soil_qi,
            t.moisture,
            t.fallow,
            t.seed_bank,
            s.qi,
            s.shortage
        FROM spirit_terraces t JOIN settlements s ON s.id=t.settlement
           ORDER BY t.id'''
    ).fetchall()
    harvested = 0
    for tid, site, crop, tier, soil_qi, moist, fallow, seed_bank, site_qi, shortage in rows:
        rng = rng_for(seed, 'terrace-yr', tid, year)
        if fallow or soil_qi < 25:
            recovery = 14 + site_qi // 10
            new_soil = min(100, soil_qi + recovery)
            new_fallow = 0 if new_soil >= 50 else 1
            db.execute(
                'UPDATE spirit_terraces SET soil_qi=?,fallow=? WHERE id=?',
                (new_soil, new_fallow, tid),
            )
            db.execute(
                '''INSERT OR REPLACE INTO terrace_harvests
                   (terrace,year,crop,yield_units,soil_qi_after,was_fallow,quality)
                   VALUES(?,?,?,0,?,1,0)''',
                (tid, year, crop, new_soil),
            )
            continue

        depletion = max(4, 7 + tier * 2 - site_qi // 30)
        new_soil = max(0, soil_qi - depletion)
        quality = max(20, min(100, 25 + soil_qi // 2 + rng.randrange(-8, 12)))
        yield_u = max(1, (tier * 3 + soil_qi // 18 + (1 if seed_bank >= 10 else 0)))
        food_add = yield_u if not shortage else yield_u + 1
        new_bank = min(40, seed_bank + (1 if quality >= 65 else 0))
        new_fallow = 1 if new_soil < 25 else 0
        db.execute(
            'UPDATE spirit_terraces SET soil_qi=?,seed_bank=?,fallow=? WHERE id=?',
            (new_soil, new_bank, new_fallow, tid),
        )
        db.execute('UPDATE settlements SET food=food+? WHERE id=?', (food_add, site))
        db.execute(
            '''INSERT OR REPLACE INTO terrace_harvests
               (terrace,year,crop,yield_units,soil_qi_after,was_fallow,quality)
               VALUES(?,?,?,?,?,0,?)''',
            (tid, year, crop, yield_u, new_soil, quality),
        )
        harvested += 1
    return harvested


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'spirit-agriculture-enabled'):
        return
    seed = int(world.meta('seed'))
    establish_terraces(world.db, year, seed)
    tend_and_harvest(world.db, year, seed)


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for tid, crop, tier, soil_qi, fallow, bank, steward, yr in page_rows(
        db,
        '''SELECT id,crop,tier,soil_qi,fallow,seed_bank,steward,created_year
           FROM spirit_terraces WHERE settlement=? ORDER BY id DESC''',
        (site,),
        page,
    ):
        state = 'fallow' if fallow else 'active'
        print(
            f'Terrace #{tid} {crop} T{tier} [{state}] | soil qi {soil_qi}% '
            f'| seed bank {bank} | steward #{steward or "-"} | yr {yr}'
        )
