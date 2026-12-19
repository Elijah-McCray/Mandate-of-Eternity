"""Temporary household placements with road access and recorded return journeys."""

from dataclasses import dataclass

from mandate_sim.world.civilization import recount, record
from mandate_sim.population.mobility import relocate_household


SCHEMA = """
CREATE TABLE evacuation_placements(
    id INTEGER PRIMARY KEY, household INTEGER NOT NULL REFERENCES households(id),
    disaster INTEGER NOT NULL REFERENCES disasters(id),
    host INTEGER NOT NULL REFERENCES settlements(id), departed INTEGER NOT NULL,
    members INTEGER NOT NULL CHECK(members>0), provisions INTEGER NOT NULL CHECK(provisions>=0),
    ended INTEGER, outcome TEXT CHECK(outcome IN ('returned','resettled','dissolved')),
    CHECK((ended IS NULL)=(outcome IS NULL)), CHECK(ended IS NULL OR ended>=departed)
);
CREATE UNIQUE INDEX active_evacuation ON evacuation_placements(household) WHERE ended IS NULL;
CREATE INDEX evacuations_by_disaster ON evacuation_placements(disaster,departed);
CREATE INDEX evacuations_by_host ON evacuation_placements(host,departed);
"""


@dataclass
class Town:
    """Town data and behavior."""
    identity: int
    population: int
    capacity: int
    food: int
    shortage: int
    endangered: bool

    @property
    def room(self):
        """Room."""
        if self.shortage or self.endangered:
            return 0
        return max(0, min(self.capacity - self.population, (self.food - self.population // 6) // 2))


def towns_at_risk(db):
    """Towns at risk.

    Parameters: db.
    """
    return {sid: Town(sid, pop, capacity, food, shortage, bool(danger))
            for sid, pop, capacity, food, shortage, danger in db.execute('''SELECT s.id,
        s.population,min(s.capacity,h.beds),s.food,s.shortage,EXISTS(
            SELECT 1 FROM disasters d WHERE d.settlement=s.id AND d.resolved IS NULL)
        FROM settlements s JOIN settlement_lodging h ON h.settlement=s.id''')}


def corridors(db, year):
    """Corridors.

    Parameters: db, year.
    """
    routes = {}
    for first, second, condition in db.execute('''SELECT
        first,
        second,
        condition
    FROM roads
        WHERE opened<=? AND blocked_until<? AND condition>=30
        ORDER BY condition DESC,first,second''', (year, year)):
        routes.setdefault(first, {})[second] = condition
        routes.setdefault(second, {})[first] = condition
    return routes


def candidates(db, origin, year, limit):
    """Candidates.

    Parameters: db, origin, year, limit.
    """
    return db.execute('''SELECT h.id,h.steward,count(m.person) FROM households h
        JOIN household_members m ON m.household=h.id AND m.departed IS NULL
        JOIN people p ON p.id=m.person
        WHERE h.home=? AND h.dissolved IS NULL
          AND NOT EXISTS (SELECT 1 FROM evacuation_placements e WHERE e.household=h.id AND e.ended IS NULL)
          AND NOT EXISTS (SELECT 1 FROM household_moves x WHERE x.household=h.id AND x.year=?)
          AND NOT EXISTS (
            SELECT 1 FROM household_members n WHERE n.household=h.id AND n.departed IS NULL
                AND (EXISTS (SELECT 1 FROM away_residents a WHERE a.person=n.person)
                     OR EXISTS (SELECT 1 FROM councils c WHERE c.leader=n.person)))
        GROUP BY h.id
        HAVING sum(p.death IS NULL AND p.home=h.home)=count(m.person)
        ORDER BY sum(?-p.birth<12 OR ?-p.birth>=65) DESC,(h.id*7919+?)%10007,h.id
        LIMIT ?''', (origin, year, year, year, year, limit)).fetchall()


def ready_to_return(db, hid, host, year):
    """Ready to return.

    Parameters: db, hid, host, year.
    """
    return db.execute('''SELECT count(*),sum(p.death IS NULL AND p.home=?
        AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id))
        FROM household_members m JOIN people p ON p.id=m.person
        WHERE m.household=? AND m.departed IS NULL
          AND NOT EXISTS (SELECT 1 FROM household_moves x WHERE x.household=m.household AND x.year=?)
        HAVING count(*)>0 AND count(*)=sum(p.death IS NULL AND p.home=?
        AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id))''',
                      (host, hid, year, host)).fetchone()


def relocate(db, year, hid, source, target, size, reason):
    """Relocate.

    Parameters: db, year, hid, source, target, size, reason.
    """
    relocate_household(db, hid, source.identity, target.identity, year, size, reason)
    source.population -= size
    target.population += size


def provisions(db, origin, host, size):
    """Provisions.

    Parameters: db, origin, host, size.
    """
    carried = min(size * 2, max(0, origin.food - origin.population // 5))
    if carried:
        origin.food -= carried
        host.food += carried
        db.executemany('UPDATE settlements SET food=? WHERE id=?',
                       ((town.food, town.identity) for town in (origin, host)))
    return carried


def open_placements(db, year, towns, routes):
    """Open placements.

    Parameters: db, year, towns, routes.
    """
    emergencies = db.execute('''SELECT
        d.id,
        d.settlement,
        d.intensity,
        c.damage
    FROM disasters d
        JOIN climate_years c ON c.disaster=d.id AND c.settlement=d.settlement AND c.year=?
        WHERE d.resolved IS NULL AND (d.intensity>=55 OR c.damage>=3)
        ORDER BY d.intensity DESC,d.id''', (year,)).fetchall()
    for disaster, sid, intensity, damage in emergencies:
        origin = towns[sid]
        neighbors = routes.get(sid, {})
        room = min(30, origin.population // 35, max(4, intensity // 6 + damage))
        if room <= 0 or not any(towns[target].room for target in neighbors):
            continue
        for hid, steward, size in candidates(db, sid, year, room * 2):
            if size > room:
                continue
            host = max((towns[target] for target in neighbors if towns[target].room >= size),
                       key=lambda town: (neighbors[town.identity], town.room, -town.identity), default=None)
            if host is None:
                continue
            relocate(db, year, hid, origin, host, size, 'disaster evacuation')
            grain = provisions(db, origin, host, size)
            db.execute('''INSERT INTO evacuation_placements(household,disaster,host,departed,members,provisions)
                VALUES(?,?,?,?,?,?)''', (hid, disaster, host.identity, year, size, grain))
            record(db, year, 'household_evacuated', steward,
                   f'Household #{hid} sheltered in settlement #{host.identity} after disaster #{disaster}')
            room -= size
            if room == 0:
                break


def close(db, identity, year, outcome):
    """Close.

    Parameters: db, identity, year, outcome.
    """
    db.execute('UPDATE evacuation_placements SET ended=?,outcome=? WHERE id=?',
               (year, outcome, identity))


def settle_placements(db, year, towns, routes):
    """Settle placements.

    Parameters: db, year, towns, routes.
    """
    placements = db.execute('''SELECT
        e.id,
        e.household,
        e.host,
        d.settlement,
        d.resolved,
        h.home,
        h.dissolved,
        h.steward
    FROM evacuation_placements e
        JOIN disasters d ON d.id=e.disaster JOIN households h ON h.id=e.household
        WHERE e.ended IS NULL AND e.departed<? ORDER BY e.departed,e.id''', (year,)).fetchall()
    for identity, hid, host, sid, resolved, home, dissolved, steward in placements:
        if dissolved is not None:
            close(db, identity, year, 'dissolved')
            continue
        if home != host:
            close(db, identity, year, 'returned' if home == sid else 'resettled')
            continue
        if resolved is None:
            continue
        origin = towns[sid]
        ready = ready_to_return(db, hid, host, year) if sid in routes.get(
            host, {}) and origin.room else None
        if ready and ready[0] <= origin.room:
            relocate(db, year, hid, towns[host], origin, ready[0], 'evacuation return')
            close(db, identity, year, 'returned')
            record(db, year, 'evacuation_returned', steward,
                   f'Household #{hid} returned to settlement #{sid}')
        elif year - resolved >= 4:
            close(db, identity, year, 'resettled')
            record(db, year, 'evacuation_resettled', steward,
                   f'Household #{hid} stayed in settlement #{host}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    if not db.execute('''SELECT 1 FROM disasters WHERE resolved IS NULL AND intensity>=30
        UNION ALL SELECT 1 FROM evacuation_placements WHERE ended IS NULL LIMIT 1''').fetchone():
        return
    recount(db)
    towns = towns_at_risk(db)
    routes = corridors(db, year)
    settle_placements(db, year, towns, routes)
    open_placements(db, year, towns, routes)


def inspect(db, settlement):
    """Inspect.

    Parameters: db, settlement.
    """
    for hid, disaster, origin, host, departed, ended, outcome, size, grain in db.execute('''SELECT
        e.household,
        e.disaster,
        d.settlement,
        e.host,
        e.departed,
        e.ended,
        e.outcome,
        e.members,
        e.provisions
    FROM evacuation_placements e JOIN disasters d ON d.id=e.disaster
        WHERE d.settlement=? OR e.host=? ORDER BY e.departed DESC,e.id DESC LIMIT 25''',
                                                                                         (settlement, settlement)):
        status = f'{outcome} in {ended}' if outcome is not None else 'receiving shelter'
        print(f'Household #{hid} | disaster #{disaster} | #{origin} to #{host} in {departed}'
              f' | {size} people, {grain} grain | {status}')
