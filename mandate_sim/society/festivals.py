"""Recurring civic traditions and shared experiences between residents."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.economy.workshops import adjust
from mandate_sim.institutions import civic_rooms


SCHEMA = """
CREATE TABLE civic_traditions(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    kind TEXT NOT NULL, name TEXT NOT NULL, introduced INTEGER NOT NULL,
    next_year INTEGER NOT NULL, continuity INTEGER NOT NULL CHECK(continuity>=0),
    UNIQUE(settlement,kind)
);
CREATE TABLE festivals(
    id INTEGER PRIMARY KEY, tradition INTEGER NOT NULL REFERENCES civic_traditions(id),
    year INTEGER NOT NULL, host INTEGER REFERENCES people(id), food INTEGER NOT NULL,
    funds INTEGER NOT NULL, success INTEGER NOT NULL CHECK(success IN (0,1)), reason TEXT,
    UNIQUE(tradition,year)
);
CREATE TABLE festival_attendance(
    festival INTEGER NOT NULL REFERENCES festivals(id), person INTEGER NOT NULL REFERENCES people(id),
    part TEXT NOT NULL CHECK(part IN ('organizer','guest','performer')),
    PRIMARY KEY(festival,person)
);
CREATE INDEX festivals_by_attendee ON festival_attendance(person,festival);
CREATE TABLE settlement_cohesion(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    cohesion INTEGER NOT NULL CHECK(cohesion BETWEEN 0 AND 100), updated INTEGER NOT NULL
);
"""


@dataclass(frozen=True)
class Festival:
    """Festival data and behavior."""
    key: str
    name: str
    interval: int
    food: int
    goods: str
    priority: str


CATALOG = (
    Festival('harvest', 'First Sheaf Gathering', 4, 14, 'ceramics', 'granaries'),
    Festival('lantern', 'Lantern Meeting', 5, 10, 'paper', 'roads'),
    Festival('healers', 'Remembrance of Healers', 6, 8, 'cloth', 'clinics'),
    Festival('artisans', "Makers' Fair", 4, 12, 'fittings', 'workshops'),
)

DESCRIPTORS = {festival.key: festival for festival in CATALOG}


def register(db, year):
    """Register.

    Parameters: db, year.
    """
    db.execute('''INSERT OR IGNORE INTO settlement_cohesion(settlement,cohesion,updated)
        SELECT id,50,? FROM settlements''', (year,))


def introduce(world, year):
    """Introduce.

    Parameters: world, year.
    """
    from mandate_sim.society.society import rng_for
    from mandate_sim.society import festival_packs

    db = world.db
    catalog = CATALOG + festival_packs.definitions(db, enabled_only=True)
    seed = int(world.meta('seed'))
    sites = db.execute('''SELECT
        s.id,
        c.leader,
        c.policy,
        s.population
    FROM settlements s
        JOIN councils c ON c.settlement=s.id
        WHERE s.population>=75 AND c.leader IS NOT NULL AND s.shortage=0
          AND (s.id+?)%4=0 AND (SELECT count(*) FROM civic_traditions t WHERE t.settlement=s.id)<2
        ORDER BY s.id''', (year,)).fetchall()
    for sid, host, policy, _ in sites:
        known = {kind for (kind,) in db.execute(
            'SELECT kind FROM civic_traditions WHERE settlement=?', (sid,))}
        rng = rng_for(seed, 'festival-tradition', sid, year)
        descriptor = max((festival for festival in catalog if festival.key not in known),
                         key=lambda festival: rng.randrange(14) + (10 if festival.priority == policy else 0))
        tradition = db.execute('''INSERT INTO civic_traditions(settlement,kind,name,introduced,next_year,continuity)
            VALUES(?,?,?,?,?,0)''', (sid, descriptor.key, descriptor.name, year, year + 1)).lastrowid
        record(db, year, 'tradition_started', host,
               f'Settlement #{sid} began tradition #{tradition}, {descriptor.name}')


def reserve(db, home, food, funds):
    """Reserve.

    Parameters: db, home, food, funds.
    """
    balances = db.execute('''SELECT
        s.food,
        e.treasury
    FROM settlements s
        JOIN settlement_economy e ON e.settlement=s.id WHERE s.id=?''', (home,)).fetchone()
    if balances is None or balances[0] < food or balances[1] < funds:
        return False
    db.execute('UPDATE settlements SET food=food-? WHERE id=?', (food, home))
    db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (funds, home))
    return True


def attendees(db, year, seed, home, host, cap, event):
    """Attendees.

    Parameters: db, year, seed, home, host, cap, event.
    """
    people = db.execute('''SELECT
        p.id,
        f.profession
    FROM people p JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=12
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
        ORDER BY p.id=? DESC,(p.id*4339+?)%100003,p.id LIMIT ?''',
                        (home, year, host, seed % 100003, cap)).fetchall()
    db.executemany('INSERT INTO festival_attendance VALUES(?,?,?)',
                   ((event, pid, 'organizer' if pid == host else 'performer' if work in ('scribe', 'artisan') else 'guest')
                    for pid, work in people))
    return len(people)


def convene(world, year):
    """Convene.

    Parameters: world, year.
    """
    from mandate_sim.society import festival_packs

    db = world.db
    descriptors = {**DESCRIPTORS, **{f.key: f for f in festival_packs.definitions(db)}}
    seed = int(world.meta('seed'))
    upcoming = db.execute('''SELECT
        t.id,
        t.settlement,
        t.kind,
        t.name,
        c.leader,
        s.population,
        s.shortage
    FROM civic_traditions t JOIN councils c ON c.settlement=t.settlement
        JOIN settlements s ON s.id=t.settlement WHERE t.next_year<=? ORDER BY t.id''', (year,)).fetchall()
    for tradition, home, key, name, host, population, shortage in upcoming:
        descriptor = descriptors[key]
        food = max(3, population * descriptor.food // 1000)
        funds = max(2, population // 115)
        proceed = not shortage and host is not None and reserve(db, home, food, funds)
        cancelled = None if proceed else ('shortage' if shortage else 'insufficient support')
        event = db.execute('''INSERT INTO festivals(tradition,year,host,food,funds,success,reason)
            VALUES(?,?,?,?,?,?,?)''', (tradition, year, host, food if proceed else 0, funds if proceed else 0,
                                       int(proceed), cancelled)).lastrowid
        db.execute('UPDATE civic_traditions SET next_year=?,continuity=continuity+? WHERE id=?',
                   (year + descriptor.interval, int(proceed), tradition))
        if not proceed:
            db.execute('UPDATE settlement_cohesion SET cohesion=max(0,cohesion-3),updated=? WHERE settlement=?',
                       (year, home))
            record(db, year, 'festival_cancelled', host,
                   f'{name} in settlement #{home} cancelled: {cancelled}')
            continue
        room = civic_rooms.reserve(db, home, year, 'festival', event, host)
        civic_rooms.finish(db, room, reason='gathering held' if room not in (
            None, -1) else 'outdoor gathering')
        supplies = adjust(db, home, descriptor.goods, -2)
        from mandate_sim.society import festival_arts
        arts = festival_arts.stage(db, event, home, key, year)
        cap = max(8, min(65, population // 17 + 4 * int(supplies)))
        count = attendees(db, year, seed + event, home, host, cap, event)
        gain = 2 + int(supplies) + min(4, count // 15) + arts
        db.execute('UPDATE settlement_cohesion SET cohesion=min(100,cohesion+?),updated=? WHERE settlement=?',
                   (gain, year, home))
        record(db, year, 'festival_held', host,
               f'{name} #{event} drew {count} residents in settlement #{home}')


def cool(db, year):
    """Cool.

    Parameters: db, year.
    """
    db.execute('''UPDATE settlement_cohesion SET cohesion=cohesion+
        CASE WHEN cohesion>50 THEN -1 WHEN cohesion<50 THEN 1 ELSE 0 END,updated=?
        WHERE updated<? AND cohesion<>50''', (year, year - 1))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    register(world.db, year)
    cool(world.db, year)
    introduce(world, year)
    convene(world, year)


def shared(db, first, second, year):
    """Shared.

    Parameters: db, first, second, year.
    """
    return db.execute('''SELECT 1 FROM festival_attendance a JOIN festival_attendance b ON b.festival=a.festival
        JOIN festivals f ON f.id=a.festival WHERE a.person=? AND b.person=? AND f.success=1 AND f.year>=?
        LIMIT 1''', (first, second, year - 4)).fetchone() is not None


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    row = db.execute('SELECT cohesion FROM settlement_cohesion WHERE settlement=?',
                     (sid,)).fetchone()
    if row:
        print(f'Settlement #{sid} | civic cohesion {row[0]}/100')
    for name, since, due, count in db.execute('''SELECT
        name,
        introduced,
        next_year,
        continuity
    FROM civic_traditions
        WHERE settlement=? ORDER BY introduced,id''', (sid,)):
        print(f'{name} | since {since} | next {due} | held {count} times')
    for event, name, year, food, funds, success, reason in db.execute('''SELECT
        f.id,
        t.name,
        f.year,
        f.food,
        f.funds,
        f.success,
        f.reason
    FROM festivals f JOIN civic_traditions t ON t.id=f.tradition WHERE t.settlement=?
        ORDER BY f.year DESC,f.id DESC LIMIT 18''', (sid,)):
        print(f'Festival #{event} {name} | year {year} | ' +
              (f'{food} food and {funds} coins' if success else f'cancelled ({reason})'))
