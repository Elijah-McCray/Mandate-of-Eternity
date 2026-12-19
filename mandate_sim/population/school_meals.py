"""School meals paid for by towns, with grain sourced from real settlement stock."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE school_meal_orders(
    school INTEGER NOT NULL REFERENCES schools(id), year INTEGER NOT NULL,
    supplier INTEGER NOT NULL REFERENCES settlements(id),
    meals INTEGER NOT NULL CHECK(meals>0), cost INTEGER NOT NULL CHECK(cost>0),
    PRIMARY KEY(school,year)
);
CREATE TABLE school_meal_servings(
    school INTEGER NOT NULL, year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
    PRIMARY KEY(school,year,person),
    FOREIGN KEY(school,year) REFERENCES school_meal_orders(school,year)
);
CREATE INDEX meals_by_person ON school_meal_servings(person,year);
"""


def participants(db, school, year):
    """Participants.

    Parameters: db, school, year.
    """
    return db.execute('''SELECT p.id FROM school_enrollment e JOIN people p ON p.id=e.person
        LEFT JOIN household_members m ON m.person=p.id AND m.departed IS NULL
        LEFT JOIN households h ON h.id=m.household
        JOIN school_attendance a ON a.person=e.person AND a.enrollment=e.started AND a.year=? AND a.status='present'
        WHERE e.school=? AND e.departed IS NULL AND p.death IS NULL
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
        ORDER BY coalesce(h.savings,0),p.birth DESC,e.learning,p.id''', (year, school)).fetchall()


def suppliers(db, town, year):
    """Suppliers.

    Parameters: db, town, year.
    """
    return db.execute('''WITH sources(id,price,condition) AS (
        SELECT ?,1,100
        UNION ALL
        SELECT CASE WHEN r.first=? THEN r.second ELSE r.first END,2,r.condition
        FROM roads r JOIN regional_relations k ON k.first=r.first AND k.second=r.second
        WHERE (r.first=? OR r.second=?) AND r.opened<=? AND r.blocked_until<?
          AND r.condition>=45 AND (k.pact_since IS NOT NULL OR k.trust>=55)
    )
    SELECT s.id,q.price,min(q.condition,s.food-s.population/4)
    FROM sources q JOIN settlements s ON s.id=q.id
    JOIN settlement_economy e ON e.settlement=s.id
    WHERE s.shortage=0 AND s.food>s.population/4
      AND NOT EXISTS (SELECT 1 FROM disasters d WHERE d.settlement=s.id AND d.resolved IS NULL)
    ORDER BY q.price,q.condition DESC,s.id''', (town, town, town, town, year, year)).fetchall()


def serve(db, school, town, year, shortage):
    """Serve.

    Parameters: db, school, town, year, shortage.
    """
    pupils = participants(db, school, year)
    if not pupils:
        return set()
    funds, policy = db.execute('''SELECT
        e.treasury,
        c.policy
    FROM settlement_economy e
        JOIN councils c ON c.settlement=e.settlement WHERE e.settlement=?''', (town,)).fetchone()
    if not shortage and (policy not in ('granaries', 'clinics') or (school + year) % 3 != 0):
        return set()
    budget = min(30, max(0, funds - 16) // 2)
    offers = [(min(len(pupils), stock, budget // price), price, supplier)
              for supplier, price, stock in suppliers(db, town, year)]
    amount, price, supplier = max(offers, key=lambda offer: (
        offer[0], -offer[1], -offer[2]), default=(0, 0, town))
    if amount <= 0:
        return set()
    cost = amount * price
    db.execute('UPDATE settlements SET food=food-? WHERE id=?', (amount, supplier))
    db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (cost, town))
    if supplier != town:
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (cost, supplier))
    db.execute('INSERT INTO school_meal_orders VALUES(?,?,?,?,?)',
               (school, year, supplier, amount, cost))
    db.executemany('INSERT INTO school_meal_servings VALUES(?,?,?)',
                   ((school, year, pid) for (pid,) in pupils[:amount]))
    record(db, year, 'school_meals_served', None,
           f'School #{school} served {amount} pupils using grain from settlement #{supplier}')
    return {pid for (pid,) in pupils[:amount]}


def inspect(db, school):
    """Inspect.

    Parameters: db, school.
    """
    for year, supplier, meals, cost in db.execute('''SELECT
        year,
        supplier,
        meals,
        cost
    FROM school_meal_orders WHERE school=? ORDER BY year DESC LIMIT 20''', (school,)):
        print(f'Year {year} | {meals} meals | supplier settlement #{supplier} | {cost} funds')
