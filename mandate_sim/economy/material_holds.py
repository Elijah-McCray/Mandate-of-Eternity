"""Reserve physical workshop stock for scheduled work and settle it once."""

from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE TABLE work_material_holds(
    work INTEGER NOT NULL REFERENCES work_orders(id), material TEXT NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    quantity INTEGER NOT NULL CHECK(quantity>0),
    consumed INTEGER NOT NULL DEFAULT 0 CHECK(consumed BETWEEN 0 AND quantity),
    settled_tick INTEGER CHECK(settled_tick>=0), PRIMARY KEY(work,material),
    CHECK(settled_tick IS NOT NULL OR consumed=0)
);
CREATE INDEX work_material_holds_site ON work_material_holds(settlement,work DESC);
"""

SOURCE_SCHEMA = """
ALTER TABLE work_material_holds ADD COLUMN source_kind TEXT NOT NULL DEFAULT 'workshop'
    CHECK(source_kind IN ('workshop','herb storage'));
"""

MUNICIPAL_SCHEMA = """
CREATE TABLE work_municipal_holds(
    work INTEGER NOT NULL REFERENCES work_orders(id), material TEXT NOT NULL CHECK(material IN ('ore','tools')),
    settlement INTEGER NOT NULL REFERENCES settlements(id), quantity INTEGER NOT NULL CHECK(quantity>0),
    consumed INTEGER NOT NULL DEFAULT 0 CHECK(consumed BETWEEN 0 AND quantity),
    settled_tick INTEGER CHECK(settled_tick>=0), PRIMARY KEY(work,material),
    CHECK(settled_tick IS NOT NULL OR consumed=0)
);
CREATE INDEX municipal_hold_site ON work_municipal_holds(settlement,work DESC);
"""


def reserve_municipal(db, work, material, quantity):
    """Reserve municipal.

    Parameters: db, work, material, quantity.
    """
    if material not in ('ore', 'tools') or type(quantity) is not int or quantity <= 0 or not db.in_transaction:
        raise ValueError('Invalid municipal material reservation.')
    row = db.execute("SELECT site FROM work_orders WHERE id=? AND status='active'",
                     (work,)).fetchone()
    if row is None:
        return False
    db.execute('SAVEPOINT reserve_municipal_material')
    try:
        if not db.execute(f'UPDATE settlement_economy SET {material}={material}-? '
                          f'WHERE settlement=? AND {material}>=?', (quantity, row[0], quantity)).rowcount:
            return False
        db.execute('INSERT INTO work_municipal_holds(work,material,settlement,quantity) VALUES(?,?,?,?)',
                   (work, material, row[0], quantity))
        return True
    except BaseException:
        db.execute('ROLLBACK TO reserve_municipal_material')
        raise
    finally:
        db.execute('RELEASE reserve_municipal_material')


def settle_municipal(db, work, tick, percent):
    """Settle municipal.

    Parameters: db, work, tick, percent.
    """
    if not 0 <= percent <= 100:
        raise ValueError('Invalid material consumption percentage.')
    rows = db.execute('SELECT material,settlement,quantity FROM work_municipal_holds '
                      'WHERE work=? AND settled_tick IS NULL ORDER BY material', (work,)).fetchall()
    for material, site, quantity in rows:
        used = (quantity * percent + 99) // 100
        db.execute(f'UPDATE settlement_economy SET {material}={material}+? WHERE settlement=?',
                   (quantity - used, site))
        db.execute('UPDATE work_municipal_holds SET consumed=?,settled_tick=? WHERE work=? AND material=?',
                   (used, tick, work, material))
    return len(rows)


def adjust_source(db, site, material, quantity, source_kind):
    """Adjust source.

    Parameters: db, site, material, quantity, source_kind.
    """
    if source_kind == 'workshop':
        return adjust(db, site, material, quantity)
    if source_kind == 'herb storage':
        return db.execute("""UPDATE herb_patches SET stock=stock+?
            WHERE settlement=? AND herb=? AND stock+?>=0""",
                          (quantity, site, material, quantity)).rowcount == 1
    raise ValueError('Unknown material storage source.')


def reserve(db, work, material, quantity, *, source_kind='workshop'):
    """Reserve.

    Parameters: db, work, material, quantity, source_kind.
    """
    if not db.in_transaction or quantity <= 0:
        raise ValueError('Material reservations require a transaction and a positive quantity.')
    order = db.execute(
        "SELECT site FROM work_orders WHERE id=? AND status='active'", (work,)).fetchone()
    if order is None:
        return False
    site = order[0]
    db.execute('SAVEPOINT reserve_work_material')
    try:
        if not adjust_source(db, site, material, -quantity, source_kind):
            return False
        db.execute("""INSERT INTO work_material_holds(work,material,settlement,quantity,source_kind)
            VALUES(?,?,?,?,?)""", (work, material, site, quantity, source_kind))
        return True
    except BaseException:
        db.execute('ROLLBACK TO reserve_work_material')
        raise
    finally:
        db.execute('RELEASE reserve_work_material')


def settle(db, work, tick, *, consume):
    """Settle.

    Parameters: db, work, tick, consume.
    """
    municipal = settle_municipal(db, work, tick, 100 if consume else 0)
    rows = db.execute("""SELECT
        material,
        settlement,
        quantity,
        source_kind
    FROM work_material_holds
        WHERE work=? AND settled_tick IS NULL ORDER BY material""", (work,)).fetchall()
    for material, site, quantity, source_kind in rows:
        if not consume and not adjust_source(db, site, material, quantity, source_kind):
            raise ValueError(f'Cannot return held material {material} to settlement #{site}.')
        db.execute('UPDATE work_material_holds SET consumed=?,settled_tick=? WHERE work=? AND material=?',
                   (quantity if consume else 0, tick, work, material))
    return len(rows) + municipal


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for work, material, quantity, consumed, tick, source in db.execute("""SELECT
        work,
        material,
        quantity,
        consumed,
        settled_tick,
        source_kind
    FROM work_material_holds WHERE settlement=?
        UNION ALL
        SELECT work,material,quantity,consumed,settled_tick,'municipal stock'
        FROM work_municipal_holds WHERE settlement=?
        ORDER BY work DESC,material LIMIT 15 OFFSET ?""",
                                                                       (site, site, (page - 1) * 15)):
        outcome = 'held' if tick is None else f'{consumed} consumed, {quantity-consumed} returned at tick {tick}'
        print(f'Work #{work} | {quantity} {material} from {source} | {outcome}')
