"""Settle excess physical cargo when a depot loses storage capacity."""

SCHEMA = """
CREATE TABLE depot_capacity_adjustments(
    settlement INTEGER NOT NULL REFERENCES regional_depots(settlement),
    year INTEGER NOT NULL, product TEXT NOT NULL, capacity INTEGER NOT NULL CHECK(capacity>=0),
    returned INTEGER NOT NULL CHECK(returned>=0), lost INTEGER NOT NULL CHECK(lost>=0),
    PRIMARY KEY(settlement,year,product), CHECK(returned+lost>0)
);
"""


def settle(db, town, year, capacity, condition, withdraw, market):
    """Settle.

    Parameters: db, town, year, capacity, condition, withdraw, market.
    """
    stock = db.execute("""SELECT
        product,
        amount
    FROM depot_cargo WHERE settlement=? AND amount>0
        ORDER BY amount DESC,product""", (town,)).fetchall()
    excess = max(0, sum(amount for _, amount in stock) - capacity)
    for product, amount in stock:
        if not excess:
            break
        removed = min(amount, excess)
        returned = removed if condition >= 40 else removed // 2
        lost = removed - returned
        if not withdraw(db, town, product, -removed, year, 'capacity reduction'):
            raise ValueError('Depot cargo changed during capacity settlement')
        if returned and not market(db, town, product, returned):
            raise ValueError('Receiving market inventory unavailable')
        db.execute('INSERT INTO depot_capacity_adjustments VALUES(?,?,?,?,?,?)',
                   (town, year, product, capacity, returned, lost))
        excess -= removed


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for year, product, capacity, returned, lost in db.execute("""SELECT
        year,
        product,
        capacity,
        returned,
        lost
    FROM depot_capacity_adjustments WHERE settlement=? ORDER BY year DESC,product LIMIT 15 OFFSET ?""",
                                                              (town, (page - 1) * 15)):
        print(f'{year} | {product} | capacity {capacity} | returned {returned} | lost {lost}')
