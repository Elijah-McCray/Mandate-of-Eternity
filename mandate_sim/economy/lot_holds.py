"""Keep intermediate goods available for their commissioned work."""

from mandate_sim.runtime import scheduler
from mandate_sim.runtime.registry import page_rows


SCHEMA = """
ALTER TABLE service_lots ADD COLUMN reserved INTEGER NOT NULL DEFAULT 0
    CHECK(reserved BETWEEN 0 AND available);
CREATE TABLE service_lot_holds(
    work INTEGER NOT NULL REFERENCES production_orders(work),
    lot INTEGER NOT NULL REFERENCES service_lots(id),
    units INTEGER NOT NULL CHECK(units>0),
    settled_tick INTEGER CHECK(settled_tick>=0),
    outcome TEXT CHECK(outcome IN ('used','returned','expired')),
    PRIMARY KEY(work,lot),
    CHECK((settled_tick IS NULL)=(outcome IS NULL))
);
CREATE INDEX service_lot_hold_source ON service_lot_holds(lot,work) WHERE settled_tick IS NULL;
"""


def reserve(db, work, lot, units, year):
    """Reserve.

    Parameters: db, work, lot, units, year.
    """
    if not db.in_transaction or units <= 0:
        raise ValueError('Lot reservations require a transaction and a positive quantity.')
    row = db.execute(
        "SELECT site,due FROM work_orders WHERE id=? AND status='active'", (work,)).fetchone()
    if row is None:
        return False
    site, due = row
    db.execute('SAVEPOINT reserve_service_lot')
    try:
        changed = db.execute("""UPDATE service_lots SET reserved=reserved+?
            WHERE id=? AND site=? AND available-reserved>=? AND created<=? AND expires>?""",
                             (units, lot, site, units, year, due // scheduler.DAYS_PER_YEAR)).rowcount
        if not changed:
            return False
        db.execute('INSERT INTO service_lot_holds(work,lot,units) VALUES(?,?,?)', (work, lot, units))
        return True
    except BaseException:
        db.execute('ROLLBACK TO reserve_service_lot')
        raise
    finally:
        db.execute('RELEASE reserve_service_lot')


def expired(db, work, year):
    """Expired.

    Parameters: db, work, year.
    """
    return db.execute("""SELECT 1 FROM service_lot_holds h JOIN service_lots l ON l.id=h.lot
        WHERE h.work=? AND h.settled_tick IS NULL AND l.expires<=? LIMIT 1""", (work, year)).fetchone() is not None


def settle(db, work, tick, *, consume):
    """Settle.

    Parameters: db, work, tick, consume.
    """
    year = tick // scheduler.DAYS_PER_YEAR
    rows = db.execute("""SELECT
        h.lot,
        h.units,
        l.product,
        l.expires
    FROM service_lot_holds h
        JOIN service_lots l ON l.id=h.lot WHERE h.work=? AND h.settled_tick IS NULL ORDER BY h.lot""",
                      (work,)).fetchall()
    for lot, units, product, expires in rows:
        if consume and expires <= year:
            raise ValueError('Cannot consume an expired work reservation.')
        spent = units if consume else 0
        lost = units if expires <= year else 0
        changed = db.execute("""UPDATE service_lots SET reserved=reserved-?,available=available-?,
            used=used+?,discarded=discarded+? WHERE id=? AND reserved>=?""",
                             (units, spent + lost, spent, lost, lot, units)).rowcount
        if not changed:
            raise ValueError('Service lot reservation balance is inconsistent.')
        if spent:
            db.execute("""INSERT INTO service_uses(lot,year,purpose,subject,units,detail)
                VALUES(?,?,'production',?,?,?)""", (lot, year, work, spent, product))
        outcome = 'used' if spent else 'expired' if lost else 'returned'
        db.execute('UPDATE service_lot_holds SET settled_tick=?,outcome=? WHERE work=? AND lot=?',
                   (tick, outcome, work, lot))


def inspect(db, lot, page=1):
    """Inspect.

    Parameters: db, lot, page.
    """
    for work, units, tick, outcome in page_rows(db, """SELECT work,units,settled_tick,outcome
        FROM service_lot_holds WHERE lot=? ORDER BY work DESC""", (lot,), page):
        state = 'held' if tick is None else f'{outcome} at tick {tick}'
        print(f'Work #{work} | {units} units | {state}')
