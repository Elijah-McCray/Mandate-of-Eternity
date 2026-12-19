"""Paid, scheduled repairs to household-owned ordinary objects."""

from mandate_sim.economy import ordinary_goods, material_holds
from mandate_sim.economy.workshops import adjust
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get

SCHEMA = """
CREATE TABLE household_repairs(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), object INTEGER NOT NULL REFERENCES ordinary_objects(id),
    household INTEGER NOT NULL REFERENCES households(id), material TEXT NOT NULL,
    price INTEGER NOT NULL CHECK(price>0), closed INTEGER, outcome TEXT
);
CREATE UNIQUE INDEX active_household_repair ON household_repairs(object) WHERE closed IS NULL;
"""


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    if not get(db, 'household-repairs'):
        return
    rows = db.execute("""SELECT
        o.id,
        o.product,
        o.household,
        o.settlement,
        o.condition
    FROM ordinary_objects o
        JOIN households h ON h.id=o.household WHERE o.retired IS NULL AND o.condition BETWEEN 1 AND 69
          AND h.dissolved IS NULL AND h.home=o.settlement AND h.savings>=14
          AND NOT EXISTS(SELECT 1 FROM household_repairs r WHERE r.object=o.id AND r.closed IS NULL)
          AND NOT EXISTS(SELECT 1 FROM goods_warranties w WHERE w.object=o.id
              AND w.closed IS NULL AND w.expires>=? AND w.reserve>=2)
        ORDER BY o.condition,o.id""", (year,)).fetchall()
    for obj, product, household, town, condition in rows:
        worker = db.execute("""SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND f.profession='artisan'
              AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id AND w.status='active')
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 1""", (town,)).fetchone()
        if not worker or tasks.obstacle(db, worker[0], town):
            continue
        material = ordinary_goods.CATALOG[product].repair
        db.execute('SAVEPOINT household_repair_plan')
        try:
            if not db.execute("""UPDATE households SET savings=savings-6 WHERE id=?
                AND dissolved IS NULL AND savings>=14""", (household,)).rowcount:
                raise tasks.Unavailable('Repair funds unavailable')
            work = tasks.start(db, actor=worker[0], site=town, activity='repair household object',
                               slot='public workshop', now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR // 6,
                               context={'object': obj, 'household': household}, motive='repair a household possession')
            if not work or not material_holds.reserve(db, work, material, 1):
                raise tasks.Unavailable('Repairer or material unavailable')
            db.execute('INSERT INTO household_repairs(work,object,household,material,price) VALUES(?,?,?,?,6)',
                       (work, obj, household, material))
        except tasks.Unavailable:
            db.execute('ROLLBACK TO household_repair_plan')
        finally:
            db.execute('RELEASE household_repair_plan')


def settle(db, order, tick, success):
    """Settle.

    Parameters: db, order, tick, success.
    """
    year = tick // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        household,
        material,
        price
    FROM household_repairs
        WHERE work=? AND closed IS NULL""", (order.id,)).fetchone()
    if not row:
        return
    household, material, price = row
    held = material_holds.settle(db, order.id, tick, consume=success)
    if success:
        fee = price // 3
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                   (fee, order.site))
        db.execute("""INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person)
            DO UPDATE SET amount=personal_savings.amount+excluded.amount""", (order.actor, price - fee))
    else:
        if not db.execute('UPDATE households SET savings=savings+? WHERE id=? AND dissolved IS NULL',
                          (price, household)).rowcount:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (price, order.site))
        if not held and not adjust(db, order.site, material, 1):
            raise ValueError('Reserved repair material could not be returned')
    db.execute('UPDATE household_repairs SET closed=?,outcome=? WHERE work=?',
               (year, 'repaired' if success else 'refunded', order.id))


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        r.object,
        o.condition
    FROM household_repairs r
        JOIN ordinary_objects o ON o.id=r.object JOIN households h ON h.id=r.household
        WHERE r.work=? AND r.closed IS NULL AND o.retired IS NULL AND o.household=h.id
          AND o.settlement=? AND h.home=? AND h.dissolved IS NULL""", (order.id, order.site, order.site)).fetchone()
    if not row:
        return tasks.Outcome('Object or household moved', 'interrupted', 0)
    obj, before = row
    after = min(100, before + 20)
    db.execute('UPDATE ordinary_objects SET condition=? WHERE id=?', (after, obj))
    settle(db, order, order.due, True)
    record(db, year, 'household_object_repaired', order.actor,
           f'Object #{obj} repaired from {before} to {after}')
    return tasks.Outcome(f'Object #{obj} repaired to {after}')


def inspect(db, household, page=1):
    """Inspect.

    Parameters: db, household, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for work, obj, material, price, outcome in db.execute("""SELECT
        work,
        object,
        material,
        price,
        outcome
    FROM household_repairs WHERE household=? ORDER BY work DESC LIMIT 15 OFFSET ?""",
                                                          (household, (page - 1) * 15)):
        print(f'Work #{work} | object #{obj} | {material} | price {price} | {outcome or "reserved"}')
