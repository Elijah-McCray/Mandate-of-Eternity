"""Household visits financed with local food and optional prepared dishes."""

from mandate_sim.economy import production
from mandate_sim.society import hospitality_packs
from mandate_sim.society.society import edge_for, update_edge, clamp
from mandate_sim.world import causal_effects

SCHEMA = """
CREATE TABLE hospitality_visits(
    id INTEGER PRIMARY KEY, household INTEGER NOT NULL REFERENCES households(id),
    host INTEGER NOT NULL REFERENCES people(id), guest INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    food INTEGER NOT NULL CHECK(food>0), cost INTEGER NOT NULL CHECK(cost>0),
    dish INTEGER REFERENCES service_lots(id), quality INTEGER NOT NULL CHECK(quality BETWEEN 0 AND 100),
    CHECK(host<>guest), UNIQUE(household,year)
);
CREATE INDEX visits_by_guest ON hospitality_visits(guest,year DESC);
"""


def choose_guest(db, host, household, town, year):
    """Choose guest.

    Parameters: db, host, household, town, year.
    """
    return db.execute('''SELECT p.id,coalesce(r.trust,40),coalesce(r.resentment,0)
        FROM people p LEFT JOIN relationships r ON r.actor=? AND r.target=p.id
        WHERE p.home=? AND p.death IS NULL AND p.id<>? AND ?-p.birth>=18
          AND NOT EXISTS(SELECT 1 FROM household_members m WHERE m.household=? AND m.person=p.id AND m.departed IS NULL)
          AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS(SELECT 1 FROM hospitality_visits v WHERE v.guest=p.id AND v.year=?)
        ORDER BY coalesce(r.trust,40)-coalesce(r.resentment,0) DESC,(p.id*173+?)%100003,p.id LIMIT 1''',
                      (host, town, host, year, household, year, year)).fetchone()


def provision(db, year, household, town, food, required_dish):
    """Provision.

    Parameters: db, year, household, town, food, required_dish.
    """
    cost = food * 2
    db.execute('SAVEPOINT provision_hospitality')
    try:
        if not db.execute('''UPDATE households SET savings=savings-? WHERE id=?
            AND dissolved IS NULL AND savings>=?''', (cost, household, cost + 6)).rowcount:
            return None
        if not db.execute('''UPDATE settlements SET food=food-? WHERE id=? AND food-?>population/3''',
                          (food, town, food)).rowcount:
            db.execute('ROLLBACK TO provision_hospitality')
            return None
        lot = db.execute('''SELECT
            id,
            quality,
            product
        FROM service_lots WHERE site=?
            AND product IN ('reed broth','preserved greens','festival tea') AND available>reserved
            AND created<=? AND expires>? AND (? IS NULL OR product=?)
            ORDER BY quality DESC,expires,id LIMIT 1''', (town, year, year, required_dish, required_dish)).fetchone()
        supplied = lot is not None and production.consume(
            db, lot[0], year, 'hospitality', household, lot[2])
        if required_dish is not None and not supplied:
            db.execute('ROLLBACK TO provision_hospitality')
            return None
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (cost, town))
        return cost, lot[0] if supplied else None, lot[1] if supplied else 0
    except BaseException:
        db.execute('ROLLBACK TO provision_hospitality')
        raise
    finally:
        db.execute('RELEASE provision_hospitality')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    customs = hospitality_packs.definitions(db)
    hosts = db.execute('''SELECT
        h.id,
        h.home,
        h.steward,
        h.savings,
        c.policy
    FROM households h
        JOIN people p ON p.id=h.steward JOIN settlements s ON s.id=h.home
        LEFT JOIN councils c ON c.settlement=s.id
        WHERE h.dissolved IS NULL AND h.savings>=12 AND p.death IS NULL AND p.home=h.home
          AND s.shortage=0 AND s.food>s.population/3+3 AND (h.id+?)%17=0
          AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY h.id''', (year,)).fetchall()
    for household, town, host, savings, policy in hosts:
        guest = choose_guest(db, host, household, town, year)
        if not guest or guest[1] - guest[2] < 15:
            continue
        person, trust, resentment = guest
        eligible = [item for item in customs.get(
            policy, ()) if trust - resentment >= item.minimum_trust]
        custom = None
        for option in (*eligible, None):
            food = option.food if option is not None else 2 + int(savings >= 35)
            supplies = provision(db, year, household, town, food, option.dish if option else None)
            if supplies is not None:
                custom = option
                break
        else:
            continue
        cost, dish, quality = supplies
        visit = db.execute('''INSERT INTO hospitality_visits(household,host,guest,settlement,year,food,cost,dish,quality)
            VALUES(?,?,?,?,?,?,?,?,?)''', (household, host, person, town, year, food, cost, dish, quality)).lastrowid
        gain = (custom.trust_gain if custom is not None else 2) + quality // 35
        if custom is not None:
            db.execute('INSERT INTO hospitality_custom_visits VALUES(?,?,?)',
                       (visit, custom.key, gain))
        for first, second in ((host, person), (person, host)):
            edge = edge_for(db, first, second)
            edge[0] = clamp(edge[0] + gain)
            edge[1] = clamp(edge[1] + 2)
            edge[4] += 1
            update_edge(db, first, second, edge, year)
        causal_effects.emit(db, 'hospitality', visit, year, 'household_hospitality', host,
                            f'Household #{household} hosted person #{person} at visit #{visit}' +
                            (f' for {custom.name}' if custom is not None else ''), 'household visit')


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, year, host, guest, household, food, cost, dish, quality in db.execute('''SELECT
        id,
        year,
        host,
        guest,
        household,
        food,
        cost,
        dish,
        quality
    FROM hospitality_visits WHERE host=? OR guest=?
        ORDER BY year DESC,id DESC LIMIT 15 OFFSET ?''', (person, person, (page - 1) * 15)):
        print(f'Visit #{identity} | {year} | host #{host} | guest #{guest} | household #{household} '
              f'| food {food} | cost {cost} | dish {dish or "-"} | quality {quality}')
