"""Local craft supply chains, workshop capacity, and traceable output."""

from dataclasses import dataclass
from mandate_sim.economy import workshop_succession

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE craft_stock(
    settlement INTEGER NOT NULL REFERENCES settlements(id), product TEXT NOT NULL,
    units INTEGER NOT NULL CHECK(units>=0), PRIMARY KEY(settlement,product)
);
CREATE TABLE artisan_shops(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    owner INTEGER NOT NULL REFERENCES people(id), craft TEXT NOT NULL, founded INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0), closed INTEGER
);
CREATE UNIQUE INDEX working_artisan_shop ON artisan_shops(settlement,craft) WHERE closed IS NULL;
CREATE TABLE craft_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), product TEXT NOT NULL, year INTEGER NOT NULL,
    harvested INTEGER NOT NULL, produced INTEGER NOT NULL, stock INTEGER NOT NULL,
    PRIMARY KEY(settlement,product,year)
);
CREATE TABLE workshop_orders(
    shop INTEGER NOT NULL REFERENCES artisan_shops(id), year INTEGER NOT NULL,
    product TEXT NOT NULL, units INTEGER NOT NULL CHECK(units>0),
    PRIMARY KEY(shop,year)
);
"""


@dataclass(frozen=True)
class Craft:
    name: str
    product: str
    ingredients: tuple
    suitable: tuple
    yield_units: int
    capital: int


CRAFTS=(
    Craft('kiln','ceramics',(('clay',3),('wood',1)),('river valley','wetland'),4,12),
    Craft('weaving house','cloth',(('fiber',3),),('grassland','wetland'),2,10),
    Craft('papermill','paper',(('wood',2),('fiber',1)),('forest','river valley'),5,15),
    Craft('preserving shed','resin',(('wood',2),('clay',1)),('forest','highland'),3,12),
    Craft('carpentry','fittings',(('wood',3),('resin',1)),('highland','forest'),4,17),
)

RAW={
    'forest':{'wood':8,'fiber':2,'clay':2},
    'river valley':{'wood':3,'fiber':5,'clay':8},
    'grassland':{'wood':2,'fiber':8,'clay':3},
    'wetland':{'wood':2,'fiber':9,'clay':7},
    'highland':{'wood':5,'fiber':2,'clay':4},
}
PRODUCTS=('wood','fiber','clay',*(craft.product for craft in CRAFTS))


def register(db):
    db.executemany('''INSERT OR IGNORE INTO craft_stock(settlement,product,units)
          SELECT id,?,0 FROM settlements''',((product,) for product in PRODUCTS))


def adjust(db, sid, product, quantity):
    return db.execute('''UPDATE craft_stock SET units=units+? WHERE settlement=? AND product=?
        AND units+?>=0''',(quantity,sid,product,quantity)).rowcount==1


def gather(db, year):
    reports={}
    for sid,terrain,population,shortage,farmers in db.execute('''SELECT s.id,s.terrain,s.population,s.shortage,h.workers
        FROM settlements s JOIN harvest_inputs h ON h.settlement=s.id ORDER BY s.id'''):
        for product,weight in RAW[terrain].items():
            amount=max(0,(farmers//22+population//85)*weight//4)
            if shortage:
                amount=amount*3//5
            stock=db.execute('SELECT units FROM craft_stock WHERE settlement=? AND product=?',(sid,product)).fetchone()[0]
            amount=min(amount,max(0,max(30,population//3)-stock))
            adjust(db,sid,product,amount)
            reports[(sid,product)]=amount
    return reports


def choose_owner(db, home, year):
    return db.execute('''SELECT p.id,p.comprehension,f.qualified FROM people p JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 23 AND 70 AND f.profession='artisan'
        AND NOT EXISTS (SELECT 1 FROM artisan_shops a WHERE a.owner=p.id AND a.closed IS NULL)
        AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 1''',(home,year)).fetchone()


def maintain(db, year):
    workshop_succession.settle(db,year)
    inactive=db.execute('''SELECT w.id,w.settlement,w.owner,w.craft FROM artisan_shops w
        JOIN people p ON p.id=w.owner WHERE w.closed IS NULL AND (p.death IS NOT NULL OR p.home<>w.settlement)
        AND NOT EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=w.id AND c.ended IS NULL)
        ORDER BY w.id''').fetchall()
    for sid,home,old,kind in inactive:
        successor=choose_owner(db,home,year)
        if successor:
            db.execute('UPDATE artisan_shops SET owner=?,capacity=? WHERE id=?',
                       (successor[0],max(1,successor[1]//25+successor[2]),sid))
            record(db,year,'workshop_succession',successor[0],f'Inherited workshop #{sid} ({kind})')
        elif not workshop_succession.petition(db,year,sid,home,old):
            db.execute('UPDATE artisan_shops SET closed=? WHERE id=?',(year,sid))
            record(db,year,'workshop_closed',old,f'Workshop #{sid} ({kind}) closed')


def open_shops(db, year):
    sites=db.execute('''SELECT s.id,s.terrain,s.population,e.treasury,c.policy FROM settlements s
        JOIN settlement_economy e ON e.settlement=s.id JOIN councils c ON c.settlement=s.id
        WHERE s.population>=60 AND s.shortage=0 AND (s.id+?)%3=0 ORDER BY s.id''',(year,)).fetchall()
    for home,terrain,pop,treasury,policy in sites:
        known={craft for (craft,) in db.execute('SELECT craft FROM artisan_shops WHERE settlement=? AND closed IS NULL',
                                               (home,))}
        available=[craft for craft in CRAFTS if craft.name not in known and
                   (terrain in craft.suitable or policy=='workshops')]
        if not available:
            continue
        craft=min(available,key=lambda item: (item.name=='carpentry' and 'preserving shed' not in known,
                                              item.capital,item.name))
        funds=craft.capital+pop//180
        if treasury<funds:
            continue
        owner=choose_owner(db,home,year)
        if not owner:
            continue
        pid,skill,qualified=owner
        db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?',(funds,home))
        identity=db.execute('''INSERT INTO artisan_shops(settlement,owner,craft,founded,capacity)
            VALUES(?,?,?,?,?)''',(home,pid,craft.name,year,max(1,skill//25+qualified))).lastrowid
        record(db,year,'workshop_opened',pid,f'Opened a {craft.name} as workshop #{identity} in settlement #{home}')


def produce(db, year):
    crafts={craft.name:craft for craft in CRAFTS}
    production={}
    shops=db.execute('''SELECT w.id,w.settlement,w.craft,w.capacity,s.population,c.policy
        FROM artisan_shops w JOIN settlements s ON s.id=w.settlement JOIN councils c ON c.settlement=s.id
        WHERE w.closed IS NULL AND s.shortage=0 AND w.founded<?
            AND NOT EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=w.id AND c.ended IS NULL)
            AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=w.owner AND i.resolved IS NULL)
        ORDER BY w.settlement,w.id''',(year,)).fetchall()
    reserve={}
    for wid,home,kind,capacity,pop,policy in shops:
        craft=crafts[kind]
        if home not in reserve:
            reserve[home]=dict(db.execute('SELECT product,units FROM craft_stock WHERE settlement=?',(home,)))
        stock=reserve[home]
        batches=min(capacity+int(policy=='workshops'),
                    *(stock[material]//units for material,units in craft.ingredients))
        room=max(20,pop//4)-stock[craft.product]
        batches=min(batches,max(0,room//craft.yield_units))
        if batches<=0:
            continue
        for material,units in craft.ingredients:
            usage=batches*units
            if not adjust(db,home,material,-usage):
                raise ValueError(f'Insufficient reserved {material} for workshop #{wid}.')
            stock[material]-=usage
        units=batches*craft.yield_units
        adjust(db,home,craft.product,units)
        stock[craft.product]+=units
        db.execute('INSERT INTO workshop_orders VALUES(?,?,?,?)',(wid,year,craft.product,units))
        production[(home,craft.product)]=production.get((home,craft.product),0)+units
    return production


def finish(db, year, gathered, produced):
    db.executemany('INSERT INTO craft_years VALUES(?,?,?,?,?,?)',
        ((home,product,year,gathered.get((home,product),0),produced.get((home,product),0),stock)
         for home,product,stock in db.execute('SELECT settlement,product,units FROM craft_stock ORDER BY settlement,product')))


def step(db, year):
    register(db)
    maintain(db,year)
    gathered=gather(db,year)
    produced=produce(db,year)
    open_shops(db,year)
    finish(db,year,gathered,produced)


def snapshot_balances(db, year):
    db.execute('''UPDATE craft_years SET stock=s.units FROM craft_stock s WHERE craft_years.year=?
        AND craft_years.settlement=s.settlement AND craft_years.product=s.product''',(year,))


def inspect(db, sid):
    for product,stock in db.execute('SELECT product,units FROM craft_stock WHERE settlement=? ORDER BY product',(sid,)):
        print(f'{product} | {stock:,} stored')
    for wid,name,pid,year,capacity,closed in db.execute('''SELECT id,craft,owner,founded,capacity,closed
        FROM artisan_shops WHERE settlement=? ORDER BY founded DESC,id DESC LIMIT 25''',(sid,)):
        print(f'Workshop #{wid} {name} | artisan #{pid} | founded {year} | capacity {capacity}'
              + (f' | closed year {closed}' if closed is not None else ''))
