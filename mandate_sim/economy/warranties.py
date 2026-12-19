"""Funded warranties on newly purchased ordinary goods."""

from mandate_sim.economy.workshops import adjust
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE goods_warranties(
    object INTEGER PRIMARY KEY REFERENCES ordinary_objects(id), seller INTEGER NOT NULL REFERENCES settlements(id),
    issued INTEGER NOT NULL, expires INTEGER NOT NULL, reserve INTEGER NOT NULL CHECK(reserve>=0),
    closed INTEGER, CHECK(expires>issued)
);
CREATE TABLE warranty_claims(
    object INTEGER NOT NULL REFERENCES goods_warranties(object), year INTEGER NOT NULL,
    before INTEGER NOT NULL, after INTEGER NOT NULL, cost INTEGER NOT NULL CHECK(cost>0),
    PRIMARY KEY(object,year), CHECK(after>before)
);
"""


def issue(db, obj, town, year, price):
    """Issue.

    Parameters: db, obj, town, year, price.
    """
    reserve = max(2, price // 4)
    if not db.execute("""UPDATE settlement_economy SET treasury=treasury-?
        WHERE settlement=? AND treasury>=?""", (reserve, town, reserve + 8)).rowcount:
        return False
    db.execute('INSERT INTO goods_warranties VALUES(?,?,?,?,?,NULL)',
               (obj, town, year, year + 3, reserve))
    return True


def claim(db, obj, year, town, material, condition):
    """Claim.

    Parameters: db, obj, year, town, material, condition.
    """
    row = db.execute("""SELECT
        seller,
        reserve
    FROM goods_warranties
        WHERE object=? AND closed IS NULL AND expires>=?""", (obj, year)).fetchone()
    if not row or condition >= 65:
        return condition
    seller, reserve = row
    cost = 2
    if reserve < cost or not adjust(db, town, material, -1):
        return condition
    after = min(100, condition + 20)
    db.execute('UPDATE goods_warranties SET reserve=reserve-? WHERE object=?', (cost, obj))
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (cost, town))
    db.execute('INSERT INTO warranty_claims VALUES(?,?,?,?,?)', (obj, year, condition, after, cost))
    record(db, year, 'warranty_repair', None,
           f'Object #{obj} repaired under warranty for {cost} coins')
    return after


def expire(db, year):
    """Expire.

    Parameters: db, year.
    """
    for obj, town, reserve in db.execute("""SELECT
        object,
        seller,
        reserve
    FROM goods_warranties
        WHERE closed IS NULL AND expires<? ORDER BY object""", (year,)).fetchall():
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (reserve, town))
        db.execute('UPDATE goods_warranties SET reserve=0,closed=? WHERE object=?', (year, obj))


def inspect(db, obj, page=1):
    """Inspect.

    Parameters: db, obj, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    row = db.execute('SELECT seller,issued,expires,reserve,closed FROM goods_warranties WHERE object=?',
                     (obj,)).fetchone()
    if not row:
        print('No recorded warranty.')
        return
    print(
        f'Object #{obj} | seller #{row[0]} | {row[1]} to {row[2]} | reserve {row[3]} | closed {row[4]}')
    for year, before, after, cost in db.execute("""SELECT
        year,
        before,
        after,
        cost
    FROM warranty_claims
        WHERE object=? ORDER BY year DESC LIMIT 15 OFFSET ?""", (obj, (page - 1) * 15)):
        print(f'  {year} | {before} to {after} | cost {cost}')
