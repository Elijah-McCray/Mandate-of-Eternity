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
               (count,count))
    recount(db)
    average = sum(weights) / count
    for sid, fertility, population in db.execute(
            'SELECT id,fertility,population FROM settlements ORDER BY id').fetchall():
        capacity = max(12, round(population * (1.12 + 0.55 * (fertility / average - 1))))
        db.execute('UPDATE settlements SET capacity=?,food=? WHERE id=?',
                   (capacity, population // 2, sid))
    snapshot(db, world.year)


def recount(db):
    counts = dict(db.execute('SELECT home,count(*) FROM people WHERE death IS NULL GROUP BY home'))
    db.executemany('UPDATE settlements SET population=? WHERE id=?',
                   ((counts.get(sid, 0), sid) for (sid,) in db.execute(
                       'SELECT id FROM settlements ORDER BY id').fetchall()))


def record(db, year, kind, person, detail):
    db.execute('INSERT INTO events(year,kind,person,detail) VALUES(?,?,?,?)',
               (year, kind, person, detail))


def food_cycle(db, year, salt):
    """Use residents from the last committed year to calculate this year's food."""
    rng = random.Random(salt)
    global_weather = rng.randint(-12, 10)
    for sid, capacity, food, population in db.execute(
            'SELECT id,capacity,food,population FROM settlements ORDER BY id').fetchall():
        # A settlement needs workers to use its full agricultural potential.
        weather = 100 + global_weather + rng.randint(-18, 12)
        harvest = min(capacity, population * 3 // 2) * weather // 100
        if rng.randrange(28) == 0:
            harvest = harvest * 65 // 100
        available = food + harvest
        shortage = max(0, population - available)
        reserve = min(capacity // 2, max(0, available - population))
        db.execute('UPDATE settlements SET food=?,harvest=?,shortage=? WHERE id=?',
                   (reserve, harvest, shortage, sid))
    exchange_surplus(db, year)


def exchange_surplus(db, year):
    towns = {
        (x,y): [sid,name,food,shortage,capacity]
        for sid,name,x,y,food,shortage,capacity in db.execute(
            'SELECT id,name,x,y,food,shortage,capacity FROM settlements ORDER BY id')
    }
    for (x,y), town in towns.items():
        sid,name,_,shortage,_ = town
        if not shortage:
            continue
        for position in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
            if position not in towns:
                continue
            donor = towns[position]
            amount = min(shortage,max(0,donor[2]-donor[4]//5),donor[4]//8)
            if amount:
                shortage -= amount
                donor[2] -= amount
                record(db,year,'food_relief',None,f'{donor[1]} sent {amount:,} food units to {name}')
            if not shortage:
                break
        town[3] = shortage
        if shortage:
            record(db,year,'food_shortage',None,f'{name}: shortage of {shortage:,} food units')
    db.executemany('UPDATE settlements SET food=?,shortage=? WHERE id=?',
                   ((town[2],town[3],town[0]) for town in towns.values()))


def famine(db, year, salt):
    db.execute('''CREATE TEMP TABLE IF NOT EXISTS famine_victims(id INTEGER PRIMARY KEY)''')
    db.execute('DELETE FROM famine_victims')
    # Food deficits hit the very young and old harder. Cap mortality so one bad
    # harvest does not erase the whole settlement.
    db.execute('''INSERT INTO famine_victims
        SELECT p.id FROM settlements s JOIN people p ON p.home=s.id
        WHERE s.shortage>0 AND p.death IS NULL AND
          ((p.id*16807+?*104729)%10000) <
          min(1500,2500*s.shortage/max(1,s.population)) *
          CASE WHEN ?-p.birth<8 OR ?-p.birth>60 THEN 2 ELSE 1 END
        ''', (salt, year, year))
    deaths = db.execute("""INSERT INTO events(year,kind,person,detail)
        SELECT ?,'death',id,'food shortage' FROM famine_victims""", (year,)).rowcount
    db.execute('UPDATE people SET death=? WHERE id IN (SELECT id FROM famine_victims)', (year,))
    return deaths


def pair_parents(db, year, salt):
    db.execute('CREATE TEMP TABLE IF NOT EXISTS parents(mother INTEGER, father INTEGER)')
    db.execute('DELETE FROM parents')
    # Use births to approach carrying capacity slowly, with a 21-year planning
    # horizon and a local child cohort limit to avoid large baby booms.
    db.execute('''INSERT INTO parents
        WITH current AS (
            SELECT home,count(*) population,sum(?-birth<16) children
            FROM people WHERE death IS NULL GROUP BY home
        ), quotas AS (
            SELECT s.id,max(0,min((s.capacity-c.population+20)/21 + c.population/84,
                                 (s.capacity*29+99)/100-c.children)) wanted
            FROM settlements s JOIN current c ON c.home=s.id
            WHERE s.shortage=0 AND c.population<s.capacity*103/100+1
        ), mothers AS (
            SELECT p.id,p.home,row_number() OVER (
                PARTITION BY p.home ORDER BY (p.id*48271+?*69621)%2147483647,p.id
            ) rn
            FROM people p JOIN quotas q ON q.id=p.home AND q.wanted>0
            WHERE p.death IS NULL AND p.sex=0 AND ?-p.birth BETWEEN 18 AND 44
              AND NOT EXISTS (SELECT 1 FROM people c WHERE c.mother=p.id AND c.birth>=?-2)
        ), fathers AS (
            SELECT p.id,p.home,row_number() OVER (
                PARTITION BY p.home ORDER BY (p.id*69621+?*48271)%2147483647,p.id
            ) rn
            FROM people p JOIN quotas q ON q.id=p.home AND q.wanted>0
            WHERE p.death IS NULL AND p.sex=1 AND ?-p.birth BETWEEN 18 AND 58
        )
        SELECT m.id,f.id FROM mothers m JOIN fathers f USING(home,rn)
        JOIN quotas q ON q.id=m.home AND m.rn<=q.wanted
    ''', (year, salt, year, year, salt, year))


def migrate_residents(db, year, salt):
    """Relocate a bounded sample from strained settlements to neighboring towns."""
    recount(db)
    settlements = {
        (x, y): [sid, name, population, capacity, shortage]
        for sid, name, x, y, population, capacity, shortage in db.execute(
            'SELECT id,name,x,y,population,capacity,shortage FROM settlements ORDER BY id')
    }
    for (x,y), source in settlements.items():
        sid, name, population, capacity, shortage = source
        if not shortage and population <= capacity:
            continue
        options = [settlements[pos] for pos in ((x-1,y),(x+1,y),(x,y-1),(x,y+1))
                   if pos in settlements]
        if not options:
            continue
        target = max(options, key=lambda town: town[3] - town[2] if not town[4] else -1)
        limit = min(target[3] - target[2], max(1, population // 100))
        if target[4] or limit <= 0:
            continue
        moved = db.execute('''UPDATE people SET home=? WHERE id IN (
            SELECT id FROM people WHERE home=? AND death IS NULL
            AND ?-birth BETWEEN 18 AND 34 AND (id*7919+?)%13=0
            AND NOT EXISTS (SELECT 1 FROM people c WHERE c.mother=people.id
                            AND c.death IS NULL AND c.birth> ?-16)
            AND NOT EXISTS (SELECT 1 FROM people c WHERE c.father=people.id
                            AND c.death IS NULL AND c.birth> ?-16)
            ORDER BY id LIMIT ?)''', (target[0],sid,year,salt,year,year,limit)).rowcount
        if moved:
            target[2] += moved
            source[2] -= moved
            record(db, year, 'migration', None, f'{moved} adults moved from {name} to {target[1]}')
    db.executemany('UPDATE settlements SET population=? WHERE id=?',
                   ((town[2], town[0]) for town in settlements.values()))


def snapshot(db, year):
    db.execute('''INSERT INTO settlement_years
        SELECT id,?,population,food,harvest,shortage FROM settlements''', (year,))


def overview(db, sid=None):
    if sid is None:
        for row in db.execute('''SELECT id,name,terrain,population,capacity,food,qi,shortage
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
    for year, population, food, harvest, shortage in db.execute('''SELECT year,population,
            food,harvest,shortage FROM settlement_years WHERE settlement=? ORDER BY year DESC
            LIMIT 15''', (sid,)):
        print(f'Year {year} | population {population:,} | harvest {harvest:,} '
              f'| food reserve {food:,} | shortage {shortage:,}')


def show_map(db):
    print('Settlement IDs by position, north to south (* food shortage)')
    rows = {}
    for sid, y, shortage in db.execute('SELECT id,y,shortage FROM settlements ORDER BY y,x'):
        rows.setdefault(y,[]).append(f'{sid}{"*" if shortage else ""}')
    for row in rows.values():
        print(' '.join(cell.rjust(4) for cell in row))
    overview(db)
