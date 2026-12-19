"""Shared routes, crossings, repair costs, and route closures."""

from dataclasses import dataclass

from mandate_sim.economy import freight_road_priority

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE roads(
    first INTEGER NOT NULL REFERENCES settlements(id), second INTEGER NOT NULL REFERENCES settlements(id),
    opened INTEGER NOT NULL, surface TEXT NOT NULL CHECK(surface IN ('trail','graded','stone')),
    condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    crossing TEXT NOT NULL CHECK(crossing IN ('dry','ford','bridge')),
    blocked_until INTEGER NOT NULL, PRIMARY KEY(first,second), CHECK(first<second)
);
CREATE TABLE road_projects(
    id INTEGER PRIMARY KEY, first INTEGER NOT NULL, second INTEGER NOT NULL,
    program TEXT NOT NULL, started INTEGER NOT NULL, due INTEGER NOT NULL,
    coins INTEGER NOT NULL CHECK(coins>=0), tools INTEGER NOT NULL CHECK(tools>=0),
    completed INTEGER, FOREIGN KEY(first,second) REFERENCES roads(first,second)
);
CREATE UNIQUE INDEX active_road_work ON road_projects(first,second) WHERE completed IS NULL;
CREATE TABLE road_conditions(
    first INTEGER NOT NULL, second INTEGER NOT NULL, year INTEGER NOT NULL,
    condition INTEGER NOT NULL, blocked INTEGER NOT NULL CHECK(blocked IN (0,1)), wear INTEGER NOT NULL,
    PRIMARY KEY(first,second,year), FOREIGN KEY(first,second) REFERENCES roads(first,second)
);
"""


@dataclass(frozen=True)
class Route:
    """Route data and behavior."""
    first: int
    second: int
    surface: str
    condition: int
    crossing: str
    blocked_until: int


def register(db, year):
    """Register.

    Parameters: db, year.
    """
    db.execute('''INSERT OR IGNORE INTO roads
        SELECT a.id,b.id,?,'trail',58,
            CASE WHEN x.downstream=b.id OR y.downstream=a.id THEN 'ford' ELSE 'dry' END,0
        FROM settlements a JOIN settlements b ON a.id<b.id AND
            ((a.x=b.x AND abs(a.y-b.y)=1) OR (a.y=b.y AND abs(a.x-b.x)=1))
        LEFT JOIN catchments x ON x.settlement=a.id LEFT JOIN catchments y ON y.settlement=b.id''', (year,))


def complete(db, year):
    """Complete.

    Parameters: db, year.
    """
    for project, first, second, program in db.execute('''SELECT
        id,
        first,
        second,
        program
    FROM road_projects WHERE completed IS NULL AND due<=? ORDER BY id''', (year,)).fetchall():
        if program == 'bridge':
            db.execute("UPDATE roads SET crossing='bridge',condition=min(100,condition+24),blocked_until=0 WHERE first=? AND second=?",
                       (first, second))
        elif program == 'stone':
            db.execute("UPDATE roads SET surface='stone',condition=min(100,condition+25) WHERE first=? AND second=?",
                       (first, second))
        elif program == 'graded':
            db.execute("UPDATE roads SET surface='graded',condition=min(100,condition+30) WHERE first=? AND second=?",
                       (first, second))
        else:
            db.execute(
                'UPDATE roads SET condition=min(100,condition+36) WHERE first=? AND second=?', (first, second))
        db.execute('UPDATE road_projects SET completed=? WHERE id=?', (year, project))
        record(db, year, 'road_project_complete', None,
               f'{program.capitalize()} project #{project} complete on route #{first}–#{second}')


def wear(world, year):
    """Wear.

    Parameters: world, year.
    """
    db = world.db
    from mandate_sim.economy import labor_capacity
    seed = int(world.meta('seed'))
    routes = db.execute('''SELECT r.first,r.second,r.surface,r.condition,r.crossing,r.blocked_until,
            coalesce(a.damage,0)+coalesce(b.damage,0),coalesce(d1.kind,''),coalesce(d2.kind,'')
        FROM roads r LEFT JOIN climate_years a ON a.settlement=r.first AND a.year=?
        LEFT JOIN climate_years b ON b.settlement=r.second AND b.year=?
        LEFT JOIN disasters d1 ON d1.id=a.disaster LEFT JOIN disasters d2 ON d2.id=b.disaster
        ORDER BY r.first,r.second''', (year, year)).fetchall()
    for first, second, surface, condition, crossing, blocked, damage, weather_a, weather_b in routes:
        rng = rng_for(seed, 'road-condition', first, second, year)
        traffic = db.execute('''SELECT count(*) FROM market_trades WHERE year=? AND
            ((buyer=? AND seller=?) OR (buyer=? AND seller=?))''', (year - 1, first, second, second, first)).fetchone()[0]
        loss = max(1, 4 + traffic // 3 + damage // 2 - (2 if surface ==
                   'stone' else 1 if surface == 'graded' else 0))
        candidates = [row[0] for row in db.execute('''SELECT p.id FROM people p
            JOIN professions f ON f.person=p.id
            WHERE p.home IN (?,?) AND f.profession IN ('artisan','miner')
              AND p.death IS NULL ORDER BY p.id''', (first, second))]
        slots = labor_capacity.service_slots(db, year, candidates,
                                             'transport maintenance', 12)
        if slots:
            worker = slots[0]
            labor_capacity.record_service(db, year, worker, 'transport maintenance',
                                          'road', first * 1000000 + second, paid=True)
            loss = max(1, loss - 1)
            db.execute('''INSERT INTO events(year,kind,person,detail)
                VALUES(?,?,?,?)''', (year, 'road_maintenance', worker,
                                     f'Worker #{worker} maintained route #{first}-{second}'))
        flood = 'flood' in (weather_a, weather_b)
        if flood and crossing == 'ford':
            loss += 5
            if rng.randrange(3) == 0:
                blocked = max(blocked, year + 1)
        if condition < 22 and rng.randrange(8) == 0:
            blocked = max(blocked, year + 1)
        condition = max(5, condition - loss)
        db.execute('UPDATE roads SET condition=?,blocked_until=? WHERE first=? AND second=?',
                   (condition, blocked, first, second))
        db.execute('INSERT INTO road_conditions VALUES(?,?,?,?,?,?)',
                   (first, second, year, condition, int(blocked >= year), loss))
        if blocked == year + 1:
            detail = f'Route #{first}–#{second} temporarily closed'
            ev = record(db, year, 'road_closed', None, detail)
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'").fetchone():
                from mandate_sim.society import news
                news.add_notice(db, year, first, 'public works', detail, event=ev, lifetime=4)
                news.add_notice(db, year, second, 'public works', detail, event=None, lifetime=4)


def proposal(surface, crossing, condition, priorities, trust):
    """Proposal.

    Parameters: surface, crossing, condition, priorities, trust.
    """
    if crossing == 'ford' and trust >= 65 and 'roads' in priorities:
        return 'bridge', 26, 16, 3
    if condition < 48:
        return 'repair', 13, 8, 1
    if surface == 'trail' and trust >= 53 and 'roads' in priorities:
        return 'graded', 20, 12, 2
    if surface == 'graded' and trust >= 82 and priorities.count('roads') == 2:
        return 'stone', 30, 19, 3
    return None


def commission(db, year):
    """Commission.

    Parameters: db, year.
    """
    disruptions = freight_road_priority.disruptions(db, year)
    for first, second, surface, crossing, condition, trust, policy_a, policy_b in db.execute('''SELECT
        r.first,r.second,r.surface,r.crossing,r.condition,coalesce(p.trust,0),a.policy,b.policy
        FROM roads r JOIN councils a ON a.settlement=r.first JOIN councils b ON b.settlement=r.second
        LEFT JOIN regional_relations p ON p.first=r.first AND p.second=r.second
        WHERE (r.first+r.second+?)%3=0 AND NOT EXISTS (
            SELECT 1 FROM road_projects x WHERE x.first=r.first AND x.second=r.second AND x.completed IS NULL)
        ORDER BY r.first,r.second''', (year,)).fetchall():
        incident = disruptions.get((first, second), (0, 0, 0))
        freight = freight_road_priority.proposal(surface, crossing, condition, trust, incident)
        desired = freight or proposal(surface, crossing, condition, (policy_a, policy_b), trust)
        if desired is None:
            continue
        program, cost, tools, duration = desired
        contributions = ((first, (cost + 1) // 2, (tools + 1) // 2),
                         (second, cost // 2, tools // 2))
        balances = dict((sid, (coins, stock)) for sid, coins, stock in db.execute('''SELECT
            settlement,
            treasury,
            tools
        FROM settlement_economy WHERE settlement IN (?,?)''', (first, second)))
        if not all(balances[sid][0] >= coins and balances[sid][1] >= stock for sid, coins, stock in contributions):
            continue
        for sid, coins, stock in contributions:
            db.execute('UPDATE settlement_economy SET treasury=treasury-?,tools=tools-? WHERE settlement=?',
                       (coins, stock, sid))
        project = db.execute('''INSERT INTO road_projects(first,second,program,started,due,coins,tools)
            VALUES(?,?,?,?,?,?,?)''', (first, second, program, year, year + duration, cost, tools)).lastrowid
        if freight is not None:
            freight_road_priority.record_project(db, project, incident)
        record(db, year, 'road_project_started', None,
               f'{program.capitalize()} work on route #{first}–#{second}')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    register(world.db, year)
    complete(world.db, year)
    wear(world, year)


def between(db, first, second):
    """Between.

    Parameters: db, first, second.
    """
    row = db.execute('SELECT first,second,surface,condition,crossing,blocked_until FROM roads WHERE first=? AND second=?',
                     tuple(sorted((first, second)))).fetchone()
    return Route(*row) if row else None


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for first, second, surface, condition, crossing, blocked in db.execute('''SELECT
        first,
        second,
        surface,
        condition,
        crossing,
        blocked_until
    FROM roads WHERE first=? OR second=? ORDER BY first,second''',
                                                                           (sid, sid)):
        peer = second if first == sid else first
        print(f'Route to #{peer} | {surface} | {crossing} | condition {condition}/100' +
              (f' | last recorded closure through {blocked}' if blocked else ''))
    for first, second, program, year, due, completed in db.execute('''SELECT
        first,
        second,
        program,
        started,
        due,
        completed
    FROM road_projects WHERE first=? OR second=? ORDER BY started DESC,id DESC LIMIT 15''', (sid, sid)):
        print(f'{program} | route #{first}–#{second} | began {year}' +
              (f' | completed {completed}' if completed is not None else f' | due {due}'))

    freight_road_priority.inspect(db, sid)
