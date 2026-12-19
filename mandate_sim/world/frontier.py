"""Survey unsettled frontier sites and found towns with real households."""

from mandate_sim.world.civilization import LANDMARKS, NAMES, TERRAINS, record
from mandate_sim.world.climate import register as register_climate
from mandate_sim.cultivation.fauna import register as register_fauna
from mandate_sim.institutions.governance import register_town
from mandate_sim.cultivation.herbalism import register as register_herbs
from mandate_sim.population.mobility import household as track_move
from mandate_sim.society.society import rng_for
from mandate_sim.world.rules import get


SCHEMA = """
CREATE TABLE frontier_sites(
    id INTEGER PRIMARY KEY, x INTEGER NOT NULL, y INTEGER NOT NULL,
    terrain TEXT NOT NULL, fertility INTEGER NOT NULL, qi INTEGER NOT NULL,
    surveyed INTEGER NOT NULL, sponsor INTEGER NOT NULL REFERENCES settlements(id),
    claimed INTEGER REFERENCES settlements(id), UNIQUE(x,y)
);
CREATE TABLE settlement_foundings(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id), parent INTEGER NOT NULL REFERENCES settlements(id),
    site INTEGER NOT NULL UNIQUE REFERENCES frontier_sites(id), year INTEGER NOT NULL,
    households INTEGER NOT NULL CHECK(households>0), residents INTEGER NOT NULL CHECK(residents>0),
    food INTEGER NOT NULL CHECK(food>=0), funds INTEGER NOT NULL CHECK(funds>=0)
);
"""

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def survey(db, seed, year):
    """Survey.

    Parameters: db, seed, year.
    """
    coordinates = {(x, y) for x, y in db.execute('SELECT x,y FROM settlements')}
    known = {(x, y) for x, y in db.execute('SELECT x,y FROM frontier_sites WHERE claimed IS NULL')}
    for sid, x, y in db.execute('''SELECT
        s.id,
        s.x,
        s.y
    FROM settlements s
            JOIN councils c ON c.settlement=s.id JOIN settlement_economy e ON e.settlement=s.id
            WHERE s.population>=180 AND c.leader IS NOT NULL AND e.infrastructure>=12
            AND (s.id+?)%3=0 ORDER BY s.id''', (year,)).fetchall():
        options = [(x + dx, y + dy) for dx, dy in NEIGHBOR_OFFSETS
                   if (x + dx, y + dy) not in coordinates and (x + dx, y + dy) not in known]
        if not options:
            continue
        rng = rng_for(seed, 'survey', sid, year)
        position = rng.choice(options)
        terrain = rng.choice(tuple(TERRAINS))
        fertility, qi = TERRAINS[terrain]
        fertility += rng.randint(-8, 8)
        qi += rng.randint(-10, 10)
        site = db.execute('''INSERT INTO frontier_sites(x,y,terrain,fertility,qi,surveyed,sponsor)
            VALUES(?,?,?,?,?,?,?)''', (*position, terrain, fertility, qi, year, sid)).lastrowid
        known.add(position)
        record(db, year, 'frontier_surveyed', None,
               f'Settlement #{sid} surveyed frontier site #{site} at {position[0]},{position[1]}')


def sponsor_expeditions(db, seed, year):
    """Sponsor expeditions.

    Parameters: db, seed, year.
    """
    parents = db.execute('''SELECT
        s.id,
        s.population,
        s.food,
        e.treasury,
        e.infrastructure
    FROM settlements s JOIN settlement_economy e ON e.settlement=s.id
        WHERE s.population>=260 AND s.shortage=0 AND 100*s.population>=91*s.capacity
          AND s.food>=s.population/5 AND e.treasury>=max(50,s.population/15)
          AND e.infrastructure>=30 AND (s.id+?)%5=0
          AND NOT EXISTS (SELECT 1 FROM settlement_foundings f WHERE f.parent=s.id AND f.year>?)
        ORDER BY s.id''', (year, year - 12)).fetchall()
    for parent, population, food, treasury, _ in parents:
        site = db.execute('''SELECT
            id,
            x,
            y,
            terrain,
            fertility,
            qi
        FROM frontier_sites
            WHERE sponsor=? AND claimed IS NULL AND surveyed<? ORDER BY fertility DESC,qi DESC,id LIMIT 1''',
                          (parent, year)).fetchone()
        if site is None:
            continue
        rng = rng_for(seed, 'frontier', year, parent)
        emigrants = db.execute('''SELECT h.id,count(m.person) residents FROM households h
            JOIN household_members m ON m.household=h.id AND m.departed IS NULL
            JOIN people a ON a.id=h.founder JOIN people b ON b.id=h.partner
            WHERE h.home=? AND h.dissolved IS NULL AND a.death IS NULL AND b.death IS NULL
              AND ?-a.birth BETWEEN 21 AND 42 AND ?-b.birth BETWEEN 21 AND 46
              AND NOT EXISTS (SELECT 1 FROM household_moves r WHERE r.household=h.id AND r.year=?)
              AND NOT EXISTS (SELECT 1 FROM evacuation_placements e WHERE e.household=h.id AND e.ended IS NULL)
              AND NOT EXISTS (SELECT 1 FROM councils c WHERE c.leader IN (a.id,b.id))
              AND NOT EXISTS (SELECT 1 FROM household_members current
                  JOIN away_residents x ON x.person=current.person
                  WHERE current.household=h.id AND current.departed IS NULL)
            GROUP BY h.id ORDER BY (h.id*131071+?)%100003,h.id LIMIT ?''',
                               (parent, year, year, year, rng.randrange(100003), max(5, population // 36))).fetchall()
        residents = sum(size for _, size in emigrants)
        if residents < 14:
            continue
        establish(db, year, parent, site, emigrants, residents, min(food // 3, residents * 2),
                  min(treasury // 3, max(30, residents * 2)))


def establish(db, year, parent, site, emigrants, residents, food, funds):
    """Establish.

    Parameters: db, year, parent, site, emigrants, residents, food, funds.
    """
    site_id, x, y, terrain, fertility, qi = site
    name = f'{NAMES[x%len(NAMES)]} {LANDMARKS[y%len(LANDMARKS)]} ({x},{y})'
    capacity = max(residents + 12, residents * fertility // 55)
    sid = db.execute('''INSERT INTO settlements(name,x,y,terrain,fertility,qi,capacity,food,population)
        VALUES(?,?,?,?,?,?,?,?,?)''', (name, x, y, terrain, fertility, qi, capacity, food, residents)).lastrowid
    db.execute('UPDATE settlements SET food=food-?,population=population-? WHERE id=?',
               (food, residents, parent))
    db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (funds, parent))
    db.execute('INSERT INTO settlement_economy(settlement,base_capacity,treasury) VALUES(?,?,?)',
               (sid, capacity, funds))
    db.execute('UPDATE frontier_sites SET claimed=? WHERE id=?', (sid, site_id))
    db.execute('INSERT INTO settlement_foundings VALUES(?,?,?,?,?,?,?,?)',
               (sid, parent, site_id, year, len(emigrants), residents, food, funds))
    register_town(db, sid, year + 1)
    register_herbs(db, sid, terrain, qi, capacity)
    register_climate(db, sid, terrain, year)
    register_fauna(db, sid, terrain, qi, capacity)
    for hid, size in emigrants:
        db.execute('UPDATE households SET home=? WHERE id=?', (sid, hid))
        db.execute('''UPDATE people SET home=? WHERE id IN (
            SELECT person FROM household_members WHERE household=? AND departed IS NULL)''', (sid, hid))
        db.execute('INSERT INTO household_moves VALUES(?,?,?,?,?)', (hid, year, parent, sid, size))
        track_move(db, hid, parent, sid, year, 'settlement founding')
    record(db, year, 'settlement_founded', None,
           f'{name} #{sid} founded by {len(emigrants)} households from settlement #{parent}')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    seed = int(world.meta('seed'))
    survey(world.db, seed, year)
    if get(world.db, 'frontier-enabled'):
        sponsor_expeditions(world.db, seed, year)


def inspect(db, parent=None):
    """Inspect.

    Parameters: db, parent.
    """
    for sid, x, y, terrain, fertility, qi, year, sponsor, claimed in db.execute('''SELECT *
        FROM frontier_sites WHERE (? IS NULL OR sponsor=?) ORDER BY surveyed DESC,id DESC LIMIT 40''',
                                                                                (parent, parent)):
        print(f'Site #{sid} at ({x},{y}) | {terrain} | fertility {fertility} | qi {qi} '
              f'| surveyed {year} by settlement #{sponsor}' +
              (f' | founded settlement #{claimed}' if claimed else ' | unclaimed'))
