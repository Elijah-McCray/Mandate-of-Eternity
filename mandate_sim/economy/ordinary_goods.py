"""Durable ordinary goods bought from actual production lots."""

from dataclasses import dataclass

from mandate_sim.economy import production
from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import object_custody
from mandate_sim.economy import object_dependencies
from mandate_sim.economy import warranties
from mandate_sim.world.civilization import record
from mandate_sim.world import causal_effects

SCHEMA = """
CREATE TABLE ordinary_objects(
    id INTEGER PRIMARY KEY, lot INTEGER NOT NULL REFERENCES service_lots(id),
    product TEXT NOT NULL, maker INTEGER NOT NULL REFERENCES people(id),
    household INTEGER REFERENCES households(id), school INTEGER REFERENCES schools(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), acquired INTEGER NOT NULL,
    price INTEGER NOT NULL CHECK(price>0), condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    retired INTEGER, CHECK(household IS NULL OR school IS NULL)
);
CREATE INDEX ordinary_school_objects ON ordinary_objects(school,product) WHERE retired IS NULL;
CREATE INDEX ordinary_household_objects ON ordinary_objects(household,product) WHERE retired IS NULL;
CREATE TABLE ordinary_care(
    object INTEGER NOT NULL REFERENCES ordinary_objects(id), year INTEGER NOT NULL,
    before INTEGER NOT NULL, after INTEGER NOT NULL, action TEXT NOT NULL,
    PRIMARY KEY(object,year)
);
"""


@dataclass(frozen=True)
class Goods:
    """Goods data and behavior."""
    price: int
    wear: int
    repair: str


CATALOG = {
    'wooden stool': Goods(6, 3, 'fittings'), 'writing desk': Goods(12, 2, 'fittings'),
    'building tile': Goods(4, 1, 'clay'), 'woven blanket': Goods(8, 5, 'fiber'),
    'account ledger': Goods(7, 2, 'paper'), 'regional map': Goods(9, 2, 'paper'),
}


def acquire(db, year, town, product, household=None, school=None):
    """Acquire.

    Parameters: db, year, town, product, household, school.
    """
    descriptor = CATALOG[product]
    if product != 'building tile' and (household is not None or school is not None):
        if object_custody.reuse(db, year, town, product, household, school):
            return True
    lot = db.execute('''SELECT
        l.id,
        l.quality,
        o.operator
    FROM service_lots l
        JOIN production_orders o ON o.work=l.origin WHERE l.site=? AND l.product=? AND l.available>l.reserved
        AND l.created<=? AND l.expires>? ORDER BY l.quality DESC,l.expires,l.id LIMIT 1''',
                     (town, product, year, year)).fetchone()
    if not lot:
        return False
    identity, quality, maker = lot
    price = descriptor.price + quality // 25
    if household is not None:
        paid = db.execute('UPDATE households SET savings=savings-? WHERE id=? AND savings>=? AND dissolved IS NULL',
                          (price, household, price)).rowcount
    else:
        paid = db.execute('''UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?''',
                          (price, town, price)).rowcount
    if not paid:
        return False
    if not production.consume(db, identity, year, 'ordinary purchase', household or school or town, product):
        raise ValueError('Reserved ordinary goods became unavailable')
    if household is not None:
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (price, town))
    obj = db.execute('''INSERT INTO ordinary_objects(lot,product,maker,household,school,settlement,acquired,price,condition)
        VALUES(?,?,?,?,?,?,?,?,?)''', (identity, product, maker, household, school, town, year, price, max(30, quality))).lastrowid
    warranties.issue(db, obj, town, year, price)
    record(db, year, 'ordinary_goods_acquired', maker,
           f'{product} #{obj} acquired in settlement #{town}')
    return True


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    warranties.expire(db, year)
    for obj, product, household, town, before in db.execute('''SELECT
        id,
        product,
        household,
        settlement,
        condition
    FROM ordinary_objects WHERE retired IS NULL AND acquired<? ORDER BY id''', (year,)).fetchall():
        descriptor = CATALOG[product]
        after = max(0, before - descriptor.wear)
        action = 'worn'
        covered = warranties.claim(db, obj, year, town, descriptor.repair, after)
        if covered > after:
            after = covered
            action = 'warranty repair'
        elif household is None and after < 55 and adjust(db, town, descriptor.repair, -1):
            after = min(100, after + 20)
            action = 'repaired'
        if not after:
            action = 'retired'
        db.execute('UPDATE ordinary_objects SET condition=?,retired=? WHERE id=?',
                   (after, year if not after else None, obj))
        db.execute('INSERT INTO ordinary_care VALUES(?,?,?,?,?)',
                   (obj, year, before, after, action))
        if not after or before >= 40 > after:
            event = causal_effects.emit(db, 'ordinary object', obj, year, 'object_condition_changed', None,
                                        f'Object #{obj} condition fell from {before} to {after}', 'condition change')
            object_dependencies.publish(db, obj, year, event, repair=not after, reconstruction=True)


def school_desks(db, school):
    """School desks.

    Parameters: db, school.
    """
    return db.execute('''SELECT count(*) FROM ordinary_objects WHERE school=? AND product='writing desk'
        AND condition>=40 AND retired IS NULL''', (school,)).fetchone()[0]


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    object_custody.settle(db, year)
    maintain(db, year)
    for school, town in db.execute('''SELECT
        id,
        settlement
    FROM schools WHERE closed IS NULL ORDER BY id''').fetchall():
        desks = school_desks(db, school)
        if desks < 3 and (school + year) % 3 == 0:
            acquire(db, year, town, 'writing desk', school=school)
        for product in ('account ledger', 'regional map'):
            existing = db.execute('''SELECT 1 FROM ordinary_objects WHERE school=? AND product=?
                AND retired IS NULL LIMIT 1''', (school, product)).fetchone()
            if not existing and (school + year) % 4 == 0:
                acquire(db, year, town, product, school=school)
    for town, facility in db.execute('''SELECT
        settlement,
        id
    FROM civic_facilities
        WHERE closed IS NULL AND condition<85 AND (id+?)%3=0 ORDER BY id''', (year,)).fetchall():
        if acquire(db, year, town, 'building tile'):
            from mandate_sim.economy import facility_history
            condition = db.execute(
                'SELECT condition FROM civic_facilities WHERE id=?', (facility,)).fetchone()[0]
            facility_history.change(db, facility, year, min(
                100, condition + 4), 'building tile installation')
    for household, town in db.execute('''SELECT
        id,
        home
    FROM households WHERE dissolved IS NULL AND savings>=35
        AND (id+?)%19=0 ORDER BY id''', (year,)).fetchall():
        owned = {p for (p,) in db.execute('''SELECT product FROM ordinary_objects WHERE household=? AND retired IS NULL''',
                                          (household,))}
        for product in ('woven blanket', 'wooden stool'):
            if product not in owned and acquire(db, year, town, product, household=household):
                break


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, product, maker, household, school, year, condition, retired in db.execute('''SELECT
        id,
        product,
        maker,
        household,
        school,
        acquired,
        condition,
        retired
    FROM ordinary_objects WHERE settlement=?
        ORDER BY acquired DESC,id DESC LIMIT 15 OFFSET ?''', (town, (page - 1) * 15)):
        print(f'#{identity} {product} | maker #{maker} | household {household or "-"} | school {school or "-"} '
              f'| acquired {year} | condition {condition} | retired {retired or "-"}')
