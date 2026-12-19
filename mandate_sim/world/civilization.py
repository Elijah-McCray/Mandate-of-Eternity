"""Regional demographics, food reserves, and local movement."""

import math
import random


SCHEMA = """
CREATE TABLE settlements(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL,
    terrain TEXT NOT NULL, fertility INTEGER NOT NULL, qi INTEGER NOT NULL,
    capacity INTEGER NOT NULL, food INTEGER NOT NULL, population INTEGER NOT NULL,
    harvest INTEGER NOT NULL DEFAULT 0, shortage INTEGER NOT NULL DEFAULT 0,
    UNIQUE(x,y)
);
CREATE TABLE settlement_years(
    settlement INTEGER REFERENCES settlements(id), year INTEGER,
    population INTEGER NOT NULL, food INTEGER NOT NULL, harvest INTEGER NOT NULL,
    shortage INTEGER NOT NULL, PRIMARY KEY(settlement,year)
);
ALTER TABLE people ADD COLUMN home INTEGER REFERENCES settlements(id);
CREATE INDEX residents ON people(home,id) WHERE death IS NULL;
CREATE INDEX events_kind_year ON events(kind,year DESC,id DESC);
CREATE INDEX events_year ON events(year DESC,id DESC);
"""

TERRAINS = {
    'river valley': (120, 48),
    'grassland': (100, 35),
    'forest': (94, 68),
    'highland': (78, 84),
    'wetland': (86, 55),
}
NAMES = ('Jade', 'Willow', 'Cedar', 'Cloud', 'Reed', 'Phoenix', 'Silver', 'Pearl')
LANDMARKS = ('Ford', 'Vale', 'Ridge', 'Hollow', 'Gate', 'Reach', 'Basin', 'Crossing')


def install(world):
    """Install.

    Parameters: world.
    """
    db = world.db
    living = db.execute('SELECT count(*) FROM people WHERE death IS NULL').fetchone()[0]
    width = min(24, max(1, math.ceil(math.sqrt(living / 9000))))
    count = width * width
    rng = random.Random(int(world.meta('seed')))
    weights = []
    for index in range(count):
        x, y = index % width, index // width
        terrain = rng.choice(tuple(TERRAINS))
        fertility, qi = TERRAINS[terrain]
        fertility += rng.randint(-8, 8)
        qi += rng.randint(-10, 10)
        weights.append(fertility)
        name = f'{NAMES[x % 8]} {LANDMARKS[y % 8]} ({x},{y})'
        db.execute('INSERT INTO settlements VALUES(?,?,?,?,?,?,?,?,?,?,0,0)',
                   (index + 1, name, x, y, terrain, fertility, qi, 0, 0, 0))
    # Only people alive at migration can be assigned a current home.
    db.execute('UPDATE people SET home=1+((id-1+17*((id-1)/?))%?) WHERE death IS NULL',
               (count, count))
    recount(db)
    average = sum(weights) / count
    for sid, fertility, population in db.execute(
            'SELECT id,fertility,population FROM settlements ORDER BY id').fetchall():
        capacity = max(12, round(population * (1.12 + 0.55 * (fertility / average - 1))))
        db.execute('UPDATE settlements SET capacity=?,food=? WHERE id=?',
                   (capacity, population // 2, sid))
    snapshot(db, world.year)


def recount(db):
    """Recount.

    Parameters: db.
    """
    counts = dict(db.execute('SELECT home,count(*) FROM people WHERE death IS NULL GROUP BY home'))
    db.executemany('UPDATE settlements SET population=? WHERE id=?',
                   ((counts.get(sid, 0), sid) for (sid,) in db.execute(
                       'SELECT id FROM settlements ORDER BY id').fetchall()))


def record(db, year, kind, person, detail):
    """Record.

    Parameters: db, year, kind, person, detail.
    """
    return db.execute('INSERT INTO events(year,kind,person,detail) VALUES(?,?,?,?)',
                      (year, kind, person, detail)).lastrowid


def food_cycle(db, year, salt):
    """Use residents from the last committed year to calculate this year's food."""
    rng = random.Random(salt)
    for sid, capacity, food, population, workers, tools, policy, forecast, granary in db.execute('''
            SELECT s.id,s.capacity,s.food,s.population,i.workers,i.tools,c.policy,
                   w.yield_percent+coalesce(f.harvest,0)+coalesce(a.efficiency,0)+coalesce(q.irrigation,0)
                    +coalesce((SELECT max(b.strength) FROM rite_blessings b WHERE b.settlement=s.id
                        AND b.kind='harvest' AND b.began<w.year AND b.expires>=w.year),0),
                   CASE WHEN o.slots>0 THEN g.condition ELSE 0 END
            FROM settlements s JOIN harvest_inputs i ON i.settlement=s.id
            JOIN councils c ON c.settlement=s.id
            JOIN climate_years w ON w.settlement=s.id AND w.year=?
            LEFT JOIN formation_years f ON f.settlement=s.id AND f.year=w.year
            LEFT JOIN civic_facilities g ON g.settlement=s.id AND g.building='Granary' AND g.closed IS NULL
            LEFT JOIN facility_operations o ON o.facility=g.id AND o.year=w.year
            LEFT JOIN farm_yields a ON a.settlement=s.id AND a.year=w.year
            LEFT JOIN water_years q ON q.settlement=s.id AND q.year=w.year
            ORDER BY s.id''', (year,)).fetchall():
        # A settlement needs workers to use its full agricultural potential.
        weather = max(40, forecast + rng.randint(-7, 7))
        harvest = min(capacity, workers * 3 + tools * 2) * weather // 100
        if rng.randrange(28) == 0:
            harvest = harvest * 65 // 100
        available = food + harvest
        shortage = max(0, population - available)
        storage = (64 if policy == 'granaries' else 50) + granary // 4
        reserve = min(capacity * storage // 100, max(0, available - population))
        db.execute('UPDATE settlements SET food=?,harvest=?,shortage=? WHERE id=?',
                   (reserve, harvest, shortage, sid))
    exchange_surplus(db, year)


def exchange_surplus(db, year):
    """Exchange surplus.

    Parameters: db, year.
    """
    towns = {
        (x, y): [sid, name, food, shortage, capacity]
        for sid, name, x, y, food, shortage, capacity in db.execute(
            'SELECT id,name,x,y,food,shortage,capacity FROM settlements ORDER BY id')
    }
    pacts = {(first, second) for first, second in db.execute(
        'SELECT first,second FROM regional_relations WHERE pact_since IS NOT NULL')}
    leagues = dict(db.execute(
        'SELECT settlement,federation FROM federation_members WHERE left IS NULL'))
    for (x, y), town in towns.items():
        sid, name, _, shortage, _ = town
        if not shortage:
            continue
        for position in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if position not in towns:
                continue
            donor = towns[position]
            partnered = tuple(sorted((sid, donor[0]))) in pacts
            partnered = partnered or sid in leagues and leagues[sid] == leagues.get(donor[0])
            amount = min(shortage, max(0, donor[2] - donor[4] // (7 if partnered else 5)),
                         donor[4] // (5 if partnered else 8))
            if amount:
                shortage -= amount
                donor[2] -= amount
                db.execute('INSERT INTO food_shipments VALUES(?,?,?,?)',
                           (year, donor[0], sid, amount))
                record(db, year, 'food_relief', None,
                       f'{donor[1]} sent {amount:,} food units to {name}')
            if not shortage:
                break
        town[3] = shortage
        if shortage:
            record(db, year, 'food_shortage', None, f'{name}: shortage of {shortage:,} food units')
    db.executemany('UPDATE settlements SET food=?,shortage=? WHERE id=?',
                   ((town[2], town[3], town[0]) for town in towns.values()))


def famine(db, year, salt):
    """Famine.

    Parameters: db, year, salt.
    """
    if db.execute('SELECT 1 FROM settlements WHERE shortage>0 LIMIT 1').fetchone() is None:
        return 0
    db.execute('''CREATE TEMP TABLE IF NOT EXISTS famine_victims(id INTEGER PRIMARY KEY)''')
    db.execute('DELETE FROM famine_victims')
    # Food deficits hit the very young and old harder. Cap mortality so one bad
    # harvest does not erase the whole settlement.
    db.execute('''INSERT INTO famine_victims
        SELECT p.id FROM settlements s JOIN people p ON p.home=s.id
        JOIN harvest_inputs i ON i.settlement=s.id
        WHERE s.shortage>0 AND p.death IS NULL AND
          ((p.id*16807+?*104729)%10000) <
          min(1500,2500*s.shortage/max(1,s.population)) *
          (100-min(25,450*i.healers/max(1,s.population)))/100 *
          CASE WHEN ?-p.birth<8 OR ?-p.birth>60 THEN 2 ELSE 1 END
        ''', (salt, year, year))
    deaths = db.execute("""INSERT INTO events(year,kind,person,detail)
        SELECT ?,'death',id,'food shortage' FROM famine_victims""", (year,)).rowcount
    db.execute('UPDATE people SET death=? WHERE id IN (SELECT id FROM famine_victims)', (year,))
    if deaths and db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='dependency_versions'"
    ).fetchone():
        from mandate_sim.runtime import dependencies, scheduler
        tick = scheduler.year_tick(year)
        for (pid,) in db.execute('SELECT id FROM famine_victims').fetchall():
            dependencies.publish(db, 'person', pid, tick, 'worker died')
    return deaths


def migrate_residents(db, year, salt):
    """Relocate a bounded sample from strained settlements to neighboring towns."""
    from mandate_sim.population.mobility import resident

    recount(db)
    settlements = {
        (x, y): [sid, name, population, capacity, shortage]
        for sid, name, x, y, population, capacity, shortage in db.execute(
            'SELECT id,name,x,y,population,capacity,shortage FROM settlements ORDER BY id')
    }
    for (x, y), source in settlements.items():
        sid, name, population, capacity, shortage = source
        if not shortage and population <= capacity:
            continue
        options = [settlements[pos] for pos in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                   if pos in settlements]
        if not options:
            continue
        target = max(options, key=lambda town: town[3] - town[2] if not town[4] else -1)
        limit = min(target[3] - target[2], max(1, population // 100))
        if target[4] or limit <= 0:
            continue
        people = db.execute('''UPDATE people SET home=? WHERE id IN (
            SELECT id FROM people WHERE home=? AND death IS NULL
            AND ?-birth BETWEEN 18 AND 34 AND (id*7919+?)%13=0
            AND NOT EXISTS (SELECT 1 FROM household_members m
                            WHERE m.person=people.id AND m.departed IS NULL)
            AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=people.id)
            AND NOT EXISTS (SELECT 1 FROM people c WHERE c.mother=people.id
                            AND c.death IS NULL AND c.birth> ?-16)
            AND NOT EXISTS (SELECT 1 FROM people c WHERE c.father=people.id
                            AND c.death IS NULL AND c.birth> ?-16)
            ORDER BY id LIMIT ?) RETURNING id''', (target[0], sid, year, salt, year, year, limit)).fetchall()
        moved = len(people)
        if moved:
            for (pid,) in sorted(people):
                resident(db, pid, sid, target[0], year, 'settlement pressure')
            target[2] += moved
            source[2] -= moved
            record(db, year, 'migration', None, f'{moved} adults moved from {name} to {target[1]}')
    db.executemany('UPDATE settlements SET population=? WHERE id=?',
                   ((town[2], town[0]) for town in settlements.values()))


def snapshot(db, year):
    """Snapshot.

    Parameters: db, year.
    """
    db.execute('''INSERT INTO settlement_years
        SELECT id,?,population,food,harvest,shortage FROM settlements''', (year,))


def overview(db, sid=None):
    """Overview.

    Parameters: db, sid.
    """
    if sid is None:
        for row in db.execute('''SELECT
            id,
            name,
            terrain,
            population,
            capacity,
            food,
            qi,
            shortage
        FROM settlements ORDER BY y,x'''):
            print(f'#{row[0]} {row[1]} | {row[2]} | people {row[3]:,}/{row[4]:,} '
                  f'| food reserve {row[5]:,} | qi {row[6]} | shortage {row[7]:,}')
        return
    row = db.execute('SELECT name,terrain,fertility,qi,capacity FROM settlements WHERE id=?',
                     (sid,)).fetchone()
    if row is None:
        print('No such settlement.')
        return
    print(f'{row[0]} | {row[1]} | fertility {row[2]} | qi {row[3]} | capacity {row[4]:,}')
    for year, population, food, harvest, shortage in db.execute('''SELECT
        year,
        population,
        food,
        harvest,
        shortage
    FROM settlement_years WHERE settlement=? ORDER BY year DESC
            LIMIT 15''', (sid,)):
        print(f'Year {year} | population {population:,} | harvest {harvest:,} '
              f'| food reserve {food:,} | shortage {shortage:,}')


def show_map(db):
    """Show map.

    Parameters: db.
    """
    print('Settlement IDs by position, north to south (* food shortage)')
    cities = {(x, y): f'{sid}{"*" if shortage else ""}' for sid, x, y, shortage in db.execute(
        'SELECT id,x,y,shortage FROM settlements ORDER BY y,x')}
    columns = [x for x, _ in cities]
    rows = [y for _, y in cities]
    for y in range(min(rows), max(rows) + 1):
        print(' '.join(cities.get((x, y), '.').rjust(4)
              for x in range(min(columns), max(columns) + 1)))
    overview(db)
