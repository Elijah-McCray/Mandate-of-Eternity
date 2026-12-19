"""Downhill drainage, local irrigation, and water-sharing between towns."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE catchments(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    elevation INTEGER NOT NULL, spring INTEGER NOT NULL CHECK(spring>=0),
    downstream INTEGER REFERENCES settlements(id), CHECK(downstream IS NULL OR downstream<>settlement)
);
CREATE INDEX catchment_feeders ON catchments(downstream);
CREATE TABLE water_agreements(
    upper INTEGER NOT NULL REFERENCES settlements(id), lower INTEGER NOT NULL REFERENCES settlements(id),
    began INTEGER NOT NULL, share INTEGER NOT NULL CHECK(share BETWEEN 10 AND 80), ended INTEGER,
    PRIMARY KEY(upper,lower,began), CHECK(upper<>lower)
);
CREATE UNIQUE INDEX current_water_agreement ON water_agreements(upper,lower) WHERE ended IS NULL;
CREATE TABLE water_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    local_runoff INTEGER NOT NULL, inflow INTEGER NOT NULL, used INTEGER NOT NULL,
    outflow INTEGER NOT NULL, requirement INTEGER NOT NULL,
    irrigation INTEGER NOT NULL, shortage INTEGER NOT NULL,
    PRIMARY KEY(settlement,year),
    CHECK(local_runoff+inflow=used+outflow), CHECK(used>=0 AND outflow>=0)
);
"""


@dataclass(frozen=True)
class Landscape:
    """Landscape data and behavior."""
    height: int
    retention: int
    infiltration: int


LANDSCAPES = {
    'highland': Landscape(230, 5, 25),
    'forest': Landscape(155, 15, 18),
    'grassland': Landscape(115, 11, 16),
    'river valley': Landscape(65, 24, 7),
    'wetland': Landscape(34, 32, 4),
}


def position_seed(world, x, y, terrain):
    """Position seed.

    Parameters: world, x, y, terrain.
    """
    return rng_for(int(world.meta('seed')), 'catchment', x, y, terrain)


def register(world, sid, x, y, terrain):
    """Register.

    Parameters: world, sid, x, y, terrain.
    """
    rng = position_seed(world, x, y, terrain)
    landscape = LANDSCAPES[terrain]
    elevation = landscape.height + rng.randint(-15, 19)
    spring = max(0, (landscape.height + rng.randrange(70) - 110) // 35)
    world.db.execute('INSERT INTO catchments VALUES(?,?,?,NULL)', (sid, elevation, spring))


def install(world):
    """Install.

    Parameters: world.
    """
    rows = world.db.execute('''SELECT
        s.id,
        s.x,
        s.y,
        s.terrain
    FROM settlements s LEFT JOIN catchments c
        ON c.settlement=s.id WHERE c.settlement IS NULL ORDER BY s.id''').fetchall()
    for sid, x, y, terrain in rows:
        register(world, sid, x, y, terrain)
    if rows:
        route(world.db)


def route(db):
    """Route.

    Parameters: db.
    """
    cells = {(x, y): (sid, elevation) for sid, x, y, elevation in db.execute('''SELECT
        s.id,
        s.x,
        s.y,
        c.elevation
    FROM settlements s JOIN catchments c ON c.settlement=s.id''')}
    changes = []
    for (x, y), (sid, elevation) in cells.items():
        neighbors = [cells[pos] for pos in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                     if pos in cells and cells[pos][1] < elevation]
        lower = min(neighbors, key=lambda node: (node[1], node[0]))[0] if neighbors else None
        changes.append((lower, sid))
    db.executemany('UPDATE catchments SET downstream=? WHERE settlement=?', changes)


def update_agreements(db, year):
    """Update agreements.

    Parameters: db, year.
    """
    db.execute('''UPDATE water_agreements AS a SET ended=? WHERE a.ended IS NULL AND NOT EXISTS (
          SELECT 1 FROM catchments c JOIN regional_relations r
            ON r.first=min(a.upper,a.lower) AND r.second=max(a.upper,a.lower)
          WHERE c.settlement=a.upper AND c.downstream=a.lower AND r.pact_since IS NOT NULL)''', (year,))
    for upper, lower, trust in db.execute('''SELECT
        c.settlement,
        c.downstream,
        r.trust
    FROM catchments c
        JOIN regional_relations r ON r.first=min(c.settlement,c.downstream) AND r.second=max(c.settlement,c.downstream)
        WHERE r.pact_since IS NOT NULL AND NOT EXISTS (SELECT 1 FROM water_agreements a
            WHERE a.upper=c.settlement AND a.lower=c.downstream AND a.ended IS NULL)
        ORDER BY c.settlement''').fetchall():
        minimum = 22 + trust // 4
        db.execute('INSERT INTO water_agreements VALUES(?,?,?,?,NULL)',
                   (upper, lower, year, minimum))
        record(db, year, 'water_agreement', None,
               f'Settlement #{upper} reserved {minimum}% of its runoff for downstream settlement #{lower}')


def flows(db, year):
    """Flows.

    Parameters: db, year.
    """
    towns = db.execute('''SELECT s.id,c.downstream,c.spring,s.terrain,s.population,s.capacity,
        w.moisture,w.soil,e.infrastructure,p.policy,coalesce(a.share,0)
        FROM catchments c JOIN settlements s ON s.id=c.settlement
        JOIN town_climate w ON w.settlement=s.id JOIN councils p ON p.settlement=s.id
        JOIN settlement_economy e ON e.settlement=s.id
        LEFT JOIN water_agreements a ON a.upper=c.settlement AND a.lower=c.downstream AND a.ended IS NULL
        ORDER BY c.elevation DESC,c.settlement''').fetchall()
    arriving = {}
    for sid, downstream, spring, terrain, pop, capacity, moisture, soil, works, policy, share in towns:
        landscape = LANDSCAPES[terrain]
        runoff = max(0, moisture + landscape.retention -
                     landscape.infiltration - 28) * max(12, capacity) // 90
        runoff += spring * max(3, capacity // 95)
        received = arriving.get(sid, 0)
        available = runoff + received
        requirement = pop * (32 + max(0, 60 - moisture)) // 100
        # Works capture more of the channel. Agreements reserve flow first.
        usable = available * (55 + min(25, works // 4) + (7 if policy == 'granaries' else 0)) // 100
        usable = min(usable, available * (100 - share) // 100) if downstream else usable
        used = min(requirement, usable)
        outflow = available - used
        if downstream is not None:
            arriving[downstream] = arriving.get(downstream, 0) + outflow
        shortage = requirement - used
        gain = min(12, used * max(1, 85 - moisture) // max(40, requirement * 4))
        if moisture > 75 and soil < 45:
            gain = max(0, gain - 2)
        db.execute('INSERT INTO water_years VALUES(?,?,?,?,?,?,?,?,?)',
                   (sid, year, runoff, received, used, outflow, requirement, gain, shortage))
        if shortage > max(10, requirement // 2) and pop >= 50:
            detail = f'Settlement #{sid} used {used:,} water units against a requirement of {requirement:,}'
            ev = record(db, year, 'water_shortage', None, detail)
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'").fetchone():
                from mandate_sim.society import news
                news.add_notice(db, year, sid, 'hazard', detail, event=ev, lifetime=4)


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    update_agreements(db, year)
    flows(db, year)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    row = db.execute(
        'SELECT elevation,spring,downstream FROM catchments WHERE settlement=?', (sid,)).fetchone()
    if row is None:
        print('No catchment for that settlement.')
        return
    elevation, spring, downstream = row
    print(f'Settlement #{sid} | elevation {elevation} | spring index {spring}' +
          (f' | drains toward #{downstream}' if downstream else ' | local basin'))
    feeders = [str(item[0]) for item in db.execute(
        'SELECT settlement FROM catchments WHERE downstream=?', (sid,))]
    if feeders:
        print('Upstream towns', ', '.join(feeders))
    for other, share, began in db.execute('''SELECT
        lower,
        share,
        began
    FROM water_agreements
        WHERE upper=? AND ended IS NULL ORDER BY lower''', (sid,)):
        print(f'Reserves {share}% for #{other} | agreed {began}')
    for year, runoff, inflow, use, outflow, irrigation, shortage in db.execute('''SELECT
        year,
        local_runoff,
        inflow,
        used,
        outflow,
        irrigation,
        shortage
    FROM water_years
        WHERE settlement=? ORDER BY year DESC LIMIT 12''', (sid,)):
        print(f'Year {year} | runoff {runoff:,} | upstream {inflow:,} | used {use:,} | outflow {outflow:,} '
              f'| irrigation +{irrigation}% | unmet {shortage:,}')
