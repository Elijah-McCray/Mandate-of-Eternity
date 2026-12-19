"""Persistent regional weather, announced disasters, and recovery budgets."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE town_climate(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id), moisture INTEGER NOT NULL,
    temperature INTEGER NOT NULL, soil INTEGER NOT NULL CHECK(soil BETWEEN 0 AND 100),
    last_year INTEGER NOT NULL
);
CREATE TABLE disasters(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    kind TEXT NOT NULL CHECK(kind IN ('drought','flood','cold snap','wildfire')),
    began INTEGER NOT NULL, duration INTEGER NOT NULL CHECK(duration>0),
    intensity INTEGER NOT NULL CHECK(intensity BETWEEN 1 AND 100), resolved INTEGER
);
CREATE UNIQUE INDEX active_town_disaster ON disasters(settlement) WHERE resolved IS NULL;
CREATE TABLE climate_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    moisture INTEGER NOT NULL, temperature INTEGER NOT NULL, soil INTEGER NOT NULL,
    yield_percent INTEGER NOT NULL, disaster INTEGER REFERENCES disasters(id), damage INTEGER NOT NULL,
    relief INTEGER NOT NULL, PRIMARY KEY(settlement,year)
);
"""


@dataclass(frozen=True)
class TerrainClimate:
    """Terrain climate data and behavior."""
    moisture: int
    temperature: int
    soil: int


TERRAIN = {
    'river valley': TerrainClimate(64, 54, 85),
    'grassland': TerrainClimate(48, 61, 76),
    'forest': TerrainClimate(61, 49, 73),
    'highland': TerrainClimate(40, 34, 64),
    'wetland': TerrainClimate(78, 55, 66),
}


def register(db, sid, terrain, year):
    """Register.

    Parameters: db, sid, terrain, year.
    """
    normal = TERRAIN[terrain]
    db.execute('INSERT INTO town_climate VALUES(?,?,?,?,?)',
               (sid, normal.moisture, normal.temperature, normal.soil, year))


def install(db, year):
    """Install.

    Parameters: db, year.
    """
    for sid, terrain in db.execute('SELECT id,terrain FROM settlements ORDER BY id').fetchall():
        register(db, sid, terrain, year)


def severity(moisture, temperature, terrain, rng):
    """Severity.

    Parameters: moisture, temperature, terrain, rng.
    """
    if moisture < 25:
        return 'drought', 30 + (25 - moisture) * 2
    if moisture > 85 and terrain in ('river valley', 'wetland'):
        return 'flood', 27 + (moisture - 85) * 2
    if temperature < 20:
        return 'cold snap', 30 + (20 - temperature) * 2
    if moisture < 38 and temperature > 70 and terrain == 'forest' and rng.randrange(3) == 0:
        return 'wildfire', 29 + (temperature - 70) * 2
    return None


def begin(db, year, sid, kind, strength):
    """Begin.

    Parameters: db, year, sid, kind, strength.
    """
    intensity = max(1, min(100, strength))
    duration = 2 if kind in ('drought', 'cold snap') and intensity >= 45 else 1
    did = db.execute('INSERT INTO disasters(settlement,kind,began,duration,intensity) VALUES(?,?,?,?,?)',
                     (sid, kind, year, duration, intensity)).lastrowid
    record(db, year, 'disaster_started', None,
           f'{kind.capitalize()} #{did} began at settlement #{sid}')
    return did, kind, intensity


def recover(db, year):
    """Recover.

    Parameters: db, year.
    """
    for did, sid, kind in db.execute('''UPDATE disasters SET resolved=?
            WHERE resolved IS NULL AND began+duration<=? RETURNING id,settlement,kind''', (year, year)).fetchall():
        record(db, year, 'disaster_ended', None,
               f'{kind.capitalize()} #{did} ended at settlement #{sid}')


def district_weather(db, seed, year, nation):
    """District weather.

    Parameters: db, seed, year, nation.
    """
    prior = {(x, y): (moisture, temperature) for x, y, moisture, temperature in db.execute('''SELECT
        s.x,
        s.y,
        c.moisture,
        c.temperature
    FROM town_climate c JOIN settlements s ON s.id=c.settlement''')}
    for sid, x, y, terrain, moisture, temperature, soil, infrastructure, treasury, policy, pop in db.execute('''SELECT
        s.id,
        s.x,
        s.y,
        s.terrain,
        w.moisture,
        w.temperature,
        w.soil,
        e.infrastructure,
        e.treasury,
        c.policy,
        s.population
    FROM settlements s JOIN town_climate w ON w.settlement=s.id
        JOIN settlement_economy e ON e.settlement=s.id JOIN councils c ON c.settlement=s.id ORDER BY s.id''').fetchall():
        rng = rng_for(seed, 'town-climate', x, y, year)
        normal = TERRAIN[terrain]
        near = [prior[pos]
                for pos in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)) if pos in prior]
        shared_moist = sum(row[0] for row in near) // len(near) if near else normal.moisture
        shared_heat = sum(row[1] for row in near) // len(near) if near else normal.temperature
        moist = max(0, min(100, (moisture * 3 + shared_moist + normal.moisture * 6) //
                    10 + nation[0] + rng.randint(-12, 13)))
        heat = max(0, min(100, (temperature * 3 + shared_heat + normal.temperature * 6) //
                   10 + nation[1] + rng.randint(-11, 11)))
        yield sid, terrain, moist, heat, soil, infrastructure, treasury, policy, pop, rng


def mitigate(db, year, sid, kind, strength, infrastructure, treasury, policy, population):
    """Mitigate.

    Parameters: db, year, sid, kind, strength, infrastructure, treasury, policy, population.
    """
    if kind not in ('flood', 'wildfire') or infrastructure <= 0:
        return 0, 0
    loss = min(infrastructure, max(0, strength // 12))
    budget = min(treasury, max(0, population // 60))
    cost = 2 if policy in ('roads', 'granaries') else 3
    paid = min(loss, budget // cost)
    if paid:
        db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?',
                   (paid * cost, sid))
    damage = loss - paid
    if damage:
        db.execute('UPDATE settlement_economy SET infrastructure=infrastructure-? WHERE settlement=?',
                   (damage, sid))
        record(db, year, 'public_works_damage', None,
               f'{kind.capitalize()} damaged {damage} infrastructure in #{sid}')
    return damage, paid * cost


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    from mandate_sim.emergencies.civil_protection import protect

    db = world.db
    seed = int(world.meta('seed'))
    regional = rng_for(seed, 'regional-weather', year)
    nation = regional.randint(-13, 12), regional.randint(-11, 11)
    recover(db, year)
    active = {sid: (did, kind, strength) for sid, did, kind, strength in db.execute('''SELECT
        settlement,
        id,
        kind,
        intensity
    FROM disasters WHERE resolved IS NULL''')}
    for sid, terrain, moist, heat, soil, infrastructure, treasury, policy, pop, rng in district_weather(db, seed, year, nation):
        current = active.get(sid)
        threat = severity(moist, heat, terrain, rng)
        if current is None and threat and pop > 0:
            current = begin(db, year, sid, *threat)
        yield_percent = 105 - abs(moist - 58) // 4 - abs(heat - 53) // 5 + (soil - 65) // 10
        did = None
        damage = 0
        relief = 0
        if current:
            did, kind, intensity = current
            prevented = protect(db, year, sid, did, kind, intensity)
            yield_percent -= max(0, intensity // 3 - prevented)
            soil = max(0, soil - (intensity // 11 if kind in ('flood', 'wildfire') else 2))
            damage, relief = mitigate(db, year, sid, kind, intensity,
                                      infrastructure, treasury, policy, pop)
        else:
            soil = min(TERRAIN[terrain].soil, soil + 2)
        db.execute('UPDATE town_climate SET moisture=?,temperature=?,soil=?,last_year=? WHERE settlement=?',
                   (moist, heat, soil, year, sid))
        db.execute('INSERT INTO climate_years VALUES(?,?,?,?,?,?,?,?,?)',
                   (sid, year, moist, heat, soil, max(45, yield_percent), did, damage, relief))


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    state = db.execute('SELECT moisture,temperature,soil,last_year FROM town_climate WHERE settlement=?',
                       (sid,)).fetchone()
    if state is None:
        print('No such settlement.')
        return
    moisture, temperature, soil, year = state
    print(f'Year {year} | moisture {moisture} | temperature {temperature} | soil {soil}')
    for year, estimate, kind, damage, relief in db.execute('''SELECT
        y.year,
        y.yield_percent,
        d.kind,
        y.damage,
        y.relief
    FROM climate_years y LEFT JOIN disasters d ON d.id=y.disaster WHERE y.settlement=?
        ORDER BY y.year DESC LIMIT 15''', (sid,)):
        print(f'Year {year} | expected harvest {estimate}% | infrastructure damage {damage} | repairs {relief}' +
              (f' | {kind}' if kind else ''))
