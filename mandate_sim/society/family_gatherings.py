"""Local family reunions grounded in living kinship and household resources."""

from mandate_sim.society.society import edge_for, update_edge, clamp
from mandate_sim.world import causal_effects

SCHEMA = """
CREATE TABLE family_gatherings(
    id INTEGER PRIMARY KEY, household INTEGER NOT NULL REFERENCES households(id),
    guest_household INTEGER NOT NULL REFERENCES households(id),
    host INTEGER NOT NULL REFERENCES people(id), guest INTEGER NOT NULL REFERENCES people(id),
    ancestor INTEGER NOT NULL REFERENCES people(id), heirloom INTEGER REFERENCES household_heirlooms(id),
    year INTEGER NOT NULL, food INTEGER NOT NULL CHECK(food>0), cost INTEGER NOT NULL CHECK(cost>0),
    CHECK(household<>guest_household), CHECK(host<>guest), UNIQUE(household,year)
);
CREATE INDEX gatherings_by_guest ON family_gatherings(guest,year DESC);
"""


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    hosts = db.execute("""SELECT
        h.id,
        h.home,
        h.steward,
        h.savings
    FROM households h
        JOIN people p ON p.id=h.steward JOIN settlements s ON s.id=h.home
        WHERE h.dissolved IS NULL AND h.savings>=18 AND p.death IS NULL AND p.home=h.home
          AND s.shortage=0 AND s.food>s.population/3+4 AND (h.id+?)%23=0
          AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY h.id""", (year,)).fetchall()
    for household, town, host, savings in hosts:
        kin = db.execute("""WITH relatives(person,ancestor) AS (
            SELECT id,mother FROM people WHERE mother IS NOT NULL AND (id=? OR mother=? OR father=?)
            UNION SELECT id,father FROM people WHERE father IS NOT NULL AND (id=? OR mother=? OR father=?)
        ) SELECT p.id,m.household,a.ancestor FROM relatives a JOIN relatives b ON a.ancestor=b.ancestor
          JOIN people p ON p.id=b.person JOIN household_members m ON m.person=p.id AND m.departed IS NULL
          JOIN households h ON h.id=m.household
          WHERE a.person=? AND p.id<>? AND p.death IS NULL AND p.home=? AND m.household<>?
            AND h.dissolved IS NULL AND NOT EXISTS(SELECT 1 FROM away_residents x WHERE x.person=p.id)
            AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            AND NOT EXISTS(SELECT 1 FROM family_gatherings g WHERE g.year=? AND (g.host=p.id OR g.guest=p.id))
          ORDER BY p.birth,p.id,a.ancestor LIMIT 1""",
                         (host, host, host, host, host, host, host, host, town, household, year)).fetchone()
        if not kin:
            continue
        guest, other, ancestor = kin
        food = 3 + int(savings >= 40)
        cost = food * 2
        if not db.execute('UPDATE settlements SET food=food-? WHERE id=? AND food-?>population/3',
                          (food, town, food)).rowcount:
            continue
        db.execute('UPDATE households SET savings=savings-? WHERE id=?', (cost, household))
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (cost, town))
        object_row = db.execute("""SELECT id FROM household_heirlooms WHERE household=? AND site=?
            AND retired IS NULL ORDER BY created,id LIMIT 1""", (household, town)).fetchone()
        heirloom = object_row[0] if object_row else None
        identity = db.execute("""INSERT INTO family_gatherings(household,guest_household,host,guest,ancestor,
            heirloom,year,food,cost) VALUES(?,?,?,?,?,?,?,?,?)""",
                              (household, other, host, guest, ancestor, heirloom, year, food, cost)).lastrowid
        for first, second in ((host, guest), (guest, host)):
            edge = edge_for(db, first, second)
            edge[0] = clamp(edge[0] + 3)
            edge[1] = clamp(edge[1] + 2)
            edge[4] += 1
            update_edge(db, first, second, edge, year)
        causal_effects.emit(db, 'family_gathering', identity, year, 'family_reunion', host,
                            f'Household #{household} reunited with household #{other} through kin #{ancestor}',
                            'family gathering')


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, year, host, guest, ancestor, heirloom, cost in db.execute("""SELECT
        id,
        year,
        host,
        guest,
        ancestor,
        heirloom,
        cost
    FROM family_gatherings WHERE host=? OR guest=? OR ancestor=?
        ORDER BY year DESC,id DESC LIMIT 15 OFFSET ?""", (person, person, person, (page - 1) * 15)):
        print(f'Gathering #{identity} | {year} | host #{host} | guest #{guest} | kin #{ancestor}'
              f' | heirloom {heirloom or "-"} | cost {cost}')
