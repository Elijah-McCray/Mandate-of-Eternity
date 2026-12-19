"""Escrowed manufactured-goods freight over maintained local roads."""

from mandate_sim.economy.workshops import adjust
from mandate_sim.world.civilization import record
from mandate_sim.world import causal_effects
from mandate_sim.runtime import scheduler

SCHEMA = """
CREATE TABLE goods_shipments(
    id INTEGER PRIMARY KEY, buyer INTEGER NOT NULL REFERENCES settlements(id),
    seller INTEGER NOT NULL REFERENCES settlements(id), product TEXT NOT NULL,
    units INTEGER NOT NULL CHECK(units>0), price INTEGER NOT NULL CHECK(price>0),
    toll INTEGER NOT NULL CHECK(toll>=0), signed INTEGER NOT NULL, due INTEGER NOT NULL,
    escrow INTEGER NOT NULL CHECK(escrow>=0), delays INTEGER NOT NULL DEFAULT 0,
    closed INTEGER, state TEXT NOT NULL CHECK(state IN ('traveling','delivered','returned')),
    CHECK(buyer<>seller), CHECK((closed IS NULL)=(state='traveling'))
);
CREATE UNIQUE INDEX active_goods_route ON goods_shipments(buyer,seller,product) WHERE closed IS NULL;
CREATE INDEX goods_arrivals ON goods_shipments(due,id) WHERE closed IS NULL;
"""

WAKE_SCHEMA = """
CREATE TABLE goods_shipment_wakes(
    shipment INTEGER PRIMARY KEY REFERENCES goods_shipments(id),
    event INTEGER NOT NULL UNIQUE REFERENCES scheduled_events(id),
    due_tick INTEGER NOT NULL CHECK(due_tick>=0)
);
"""


def schedule_arrival(db, shipment, now, due):
    """Schedule arrival.

    Parameters: db, shipment, now, due.
    """
    event = scheduler.schedule(db, kind='goods_shipment_arrival', subject_type='goods shipment',
                               subject_id=shipment, created_tick=now, due_tick=due, phase=45,
                               dedupe_key=f'goods-arrival:{shipment}:{due}')
    db.execute('''INSERT INTO goods_shipment_wakes VALUES(?,?,?) ON CONFLICT(shipment)
        DO UPDATE SET event=excluded.event,due_tick=excluded.due_tick''', (shipment, event, due))


def resolve(db, event):
    """Resolve.

    Parameters: db, event.
    """
    wake = db.execute('SELECT event,due_tick FROM goods_shipment_wakes WHERE shipment=?',
                      (event.subject_id,)).fetchone()
    if wake == (event.id, event.due_tick):
        settle_one(db, event.due_tick // scheduler.DAYS_PER_YEAR,
                   event.subject_id, tick=event.due_tick)


def incoming(db):
    """Incoming.

    Parameters: db.
    """
    return {(town, product): units for town, product, units in db.execute('''SELECT buyer,product,sum(units)
        FROM goods_shipments WHERE closed IS NULL GROUP BY buyer,product''')}


def reserve(db, year, buyer, seller, product, units, price, toll):
    """Reserve.

    Parameters: db, year, buyer, seller, product, units, price, toll.
    """
    if min(units, price) <= 0 or toll < 0 or buyer == seller:
        raise ValueError('Invalid shipment')
    if db.execute('''SELECT 1 FROM goods_shipments WHERE buyer=? AND seller=? AND product=?
        AND closed IS NULL''', (buyer, seller, product)).fetchone():
        return False
    payment = units * (price + toll)
    db.execute('SAVEPOINT goods_reservation')
    try:
        if not db.execute('''UPDATE settlement_economy SET treasury=treasury-?
            WHERE settlement=? AND treasury>=?''', (payment, buyer, payment)).rowcount:
            return False
        if not adjust(db, seller, product, -units):
            db.execute('ROLLBACK TO goods_reservation')
            return False
        shipment = db.execute('''INSERT INTO goods_shipments(buyer,seller,product,units,price,toll,signed,due,escrow,state)
            VALUES(?,?,?,?,?,?,?,?,?,'traveling')''', (buyer, seller, product, units, price, toll, year, year + 1, payment)).lastrowid
        causal_effects.emit(db, 'goods shipment', shipment, year, 'goods_shipment_signed', None,
                            f'Shipment #{shipment} reserved {units} {product} from #{seller} for #{buyer}', 'shipment agreement')
        route = db.execute('SELECT condition FROM roads WHERE first=min(?,?) AND second=max(?,?)',
                           (buyer, seller, buyer, seller)).fetchone()
        condition = route[0] if route else 0
        now = scheduler.year_tick(year)
        duration = scheduler.DAYS_PER_YEAR // 4 + 2 * (100 - max(0, min(100, condition)))
        schedule_arrival(db, shipment, now, now + duration)
    except Exception:
        db.execute('ROLLBACK TO goods_reservation')
        raise
    finally:
        db.execute('RELEASE goods_reservation')
    return True


def advance(db, year):
    """Advance.

    Parameters: db, year.
    """
    rows = db.execute("""SELECT
        g.id,
        w.event
    FROM goods_shipments g
        LEFT JOIN goods_shipment_wakes w ON w.shipment=g.id LEFT JOIN scheduled_events e ON e.id=w.event
        WHERE g.closed IS NULL AND g.due<=? AND (e.state IS NULL OR e.state IN ('failed','cancelled','processed'))
        ORDER BY g.due,g.id""", (year,)).fetchall()
    for identity, wake in rows:
        tick = max(scheduler.frontier(db), scheduler.year_tick(year)) if wake is not None else None
        settle_one(db, year, identity, tick=tick)


def settle_one(db, year, identity, tick=None):
    """Settle one.

    Parameters: db, year, identity, tick.
    """
    row = db.execute('''SELECT
        g.id,
        g.buyer,
        g.seller,
        g.product,
        g.units,
        g.price,
        g.toll,
        g.signed,
        g.escrow,
        g.delays,
        r.condition,
        r.blocked_until
    FROM goods_shipments g LEFT JOIN roads r
        ON r.first=min(g.buyer,g.seller) AND r.second=max(g.buyer,g.seller)
        WHERE g.closed IS NULL AND g.id=?''', (identity,)).fetchone()
    if row is None:
        return
    identity, buyer, seller, product, units, price, toll, signed, escrow, delays, condition, blocked = row
    usable = condition is not None and condition >= 26 and blocked is not None and blocked < year
    if not usable and delays < 2:
        next_tick = tick + scheduler.DAYS_PER_YEAR // 2 if tick is not None else None
        due = (next_tick + scheduler.DAYS_PER_YEAR -
               1) // scheduler.DAYS_PER_YEAR if next_tick is not None else year + 1
        db.execute('UPDATE goods_shipments SET due=?,delays=delays+1 WHERE id=?', (due, identity))
        causal_effects.emit(db, 'goods shipment', identity, year, 'goods_shipment_delayed', None,
                            f'Shipment #{identity} delayed by road conditions', 'route delay')
        if next_tick is not None:
            schedule_arrival(db, identity, tick, next_tick)
        return
    destination = buyer if usable else seller
    if not adjust(db, destination, product, units):
        raise ValueError('Unable to settle goods shipment')
    if usable:
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (escrow, seller))
        db.execute('''INSERT INTO goods_trade(year,product,buyer,seller,units,price,toll)
            VALUES(?,?,?,?,?,?,?)''', (signed, product, buyer, seller, units, price, toll))
    else:
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (escrow, buyer))
    state = 'delivered' if usable else 'returned'
    db.execute('UPDATE goods_shipments SET closed=?,state=?,escrow=0 WHERE id=?',
               (year, state, identity))
    causal_effects.emit(db, 'goods shipment', identity, year, 'goods_shipment_' + state, None,
                        f'Shipment #{identity} {state}: {units} {product} between #{seller} and #{buyer}', 'shipment resolution')
    if state == 'returned' and db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'"
    ).fetchone():
        from mandate_sim.society import news
        news.add_notice(db, year, buyer, 'public works',
                        f'Shipment #{identity} ({units} {product}) from #{seller} failed: route blocked',
                        lifetime=4)


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, buyer, seller, product, units, signed, due, state, escrow, tick in db.execute('''SELECT
        g.id,
        buyer,
        seller,
        product,
        units,
        signed,
        due,
        state,
        escrow,
        w.due_tick
    FROM goods_shipments g
        LEFT JOIN goods_shipment_wakes w ON w.shipment=g.id WHERE buyer=? OR seller=?
        ORDER BY signed DESC,g.id DESC LIMIT 15 OFFSET ?''', (town, town, (page - 1) * 15)):
        print(f'#{identity} | {units} {product} | #{seller} to #{buyer} | signed {signed} '
              f'| due {due} | {state} | escrow {escrow}' +
              (f' | arrival tick {tick}' if tick is not None and state == 'traveling' else ''))
