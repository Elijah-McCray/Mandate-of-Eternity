"""Escrowed manufactured-goods freight over maintained local roads."""

from mandate_sim.economy.workshops import adjust
from mandate_sim.world.civilization import record
from mandate_sim.world import causal_effects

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


def incoming(db):
    return {(town,product):units for town,product,units in db.execute('''SELECT buyer,product,sum(units)
        FROM goods_shipments WHERE closed IS NULL GROUP BY buyer,product''')}


def reserve(db, year, buyer, seller, product, units, price, toll):
    if min(units,price)<=0 or toll<0 or buyer==seller:
        raise ValueError('Invalid shipment')
    if db.execute('''SELECT 1 FROM goods_shipments WHERE buyer=? AND seller=? AND product=?
        AND closed IS NULL''',(buyer,seller,product)).fetchone():
        return False
    payment=units*(price+toll)
    db.execute('SAVEPOINT goods_reservation')
    try:
        if not db.execute('''UPDATE settlement_economy SET treasury=treasury-?
            WHERE settlement=? AND treasury>=?''',(payment,buyer,payment)).rowcount:
            return False
        if not adjust(db,seller,product,-units):
            db.execute('ROLLBACK TO goods_reservation')
            return False
        shipment=db.execute('''INSERT INTO goods_shipments(buyer,seller,product,units,price,toll,signed,due,escrow,state)
            VALUES(?,?,?,?,?,?,?,?,?,'traveling')''',(buyer,seller,product,units,price,toll,year,year+1,payment)).lastrowid
        causal_effects.emit(db,'goods shipment',shipment,year,'goods_shipment_signed',None,
            f'Shipment #{shipment} reserved {units} {product} from #{seller} for #{buyer}','shipment agreement')
    except Exception:
        db.execute('ROLLBACK TO goods_reservation')
        raise
    finally:
        db.execute('RELEASE goods_reservation')
    return True


def advance(db, year):
    rows=db.execute('''SELECT g.id,g.buyer,g.seller,g.product,g.units,g.price,g.toll,g.signed,g.escrow,g.delays,
        r.condition,r.blocked_until FROM goods_shipments g LEFT JOIN roads r
        ON r.first=min(g.buyer,g.seller) AND r.second=max(g.buyer,g.seller)
        WHERE g.closed IS NULL AND g.due<=? ORDER BY g.due,g.id''',(year,)).fetchall()
    for identity,buyer,seller,product,units,price,toll,signed,escrow,delays,condition,blocked in rows:
        usable=condition is not None and condition>=26 and blocked<year
        if not usable and delays<2:
            db.execute('UPDATE goods_shipments SET due=?,delays=delays+1 WHERE id=?',(year+1,identity))
            causal_effects.emit(db,'goods shipment',identity,year,'goods_shipment_delayed',None,
                f'Shipment #{identity} delayed by road conditions','route delay')
            continue
        destination=buyer if usable else seller
        if not adjust(db,destination,product,units):
            raise ValueError('Unable to settle goods shipment')
        if usable:
            db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',(escrow,seller))
            db.execute('''INSERT INTO goods_trade(year,product,buyer,seller,units,price,toll)
                VALUES(?,?,?,?,?,?,?)''',(signed,product,buyer,seller,units,price,toll))
        else:
            db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',(escrow,buyer))
        state='delivered' if usable else 'returned'
        db.execute('UPDATE goods_shipments SET closed=?,state=?,escrow=0 WHERE id=?',(year,state,identity))
        causal_effects.emit(db,'goods shipment',identity,year,'goods_shipment_'+state,None,
            f'Shipment #{identity} {state}: {units} {product} between #{seller} and #{buyer}','shipment resolution')


def inspect(db, town, page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    for identity,buyer,seller,product,units,signed,due,state,escrow in db.execute('''SELECT id,buyer,seller,
        product,units,signed,due,state,escrow FROM goods_shipments WHERE buyer=? OR seller=?
        ORDER BY signed DESC,id DESC LIMIT 15 OFFSET ?''',(town,town,(page-1)*15)):
        print(f'#{identity} | {units} {product} | #{seller} to #{buyer} | signed {signed} '
              f'| due {due} | {state} | escrow {escrow}')
