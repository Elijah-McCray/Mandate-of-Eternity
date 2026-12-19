"""Municipal fitting stockpiles for repairs during tool shortages."""

from mandate_sim.economy import civic_repair_aid
from mandate_sim.economy.workshops import adjust
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE civic_repair_reserves(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    fittings INTEGER NOT NULL CHECK(fittings BETWEEN 0 AND 24)
);
CREATE TABLE civic_repair_purchases(
    settlement INTEGER NOT NULL REFERENCES civic_repair_reserves(settlement), year INTEGER NOT NULL,
    guild INTEGER NOT NULL REFERENCES guilds(id),
    fittings INTEGER NOT NULL CHECK(fittings>0), funds INTEGER NOT NULL CHECK(funds>0),
    PRIMARY KEY(settlement,year)
);
CREATE TABLE civic_reserve_repairs(
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    fittings INTEGER NOT NULL CHECK(fittings>0), PRIMARY KEY(facility,year),
    FOREIGN KEY(facility,year) REFERENCES civic_maintenance(facility,year)
);
"""


def stock(db, year):
    """Stock.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT s.id,g.id,coalesce(r.fittings,0),c.units,e.treasury,
        coalesce(p.price,5),count(f.id) FROM settlements s
        JOIN civic_facilities f ON f.settlement=s.id AND f.closed IS NULL
        JOIN guilds g ON g.settlement=s.id AND g.profession='artisan' AND g.closed IS NULL
        JOIN settlement_economy e ON e.settlement=s.id
        JOIN craft_stock c ON c.settlement=s.id AND c.product='fittings'
        LEFT JOIN civic_repair_reserves r ON r.settlement=s.id
        LEFT JOIN goods_prices p ON p.settlement=s.id AND p.product='fittings' AND p.year=?
        WHERE s.shortage=0 AND (s.id+?)%3=0 AND e.treasury>=30 AND c.units>=7
          AND NOT EXISTS (SELECT 1 FROM civic_repair_purchases x WHERE x.settlement=s.id AND x.year=?)
        GROUP BY s.id,g.id ORDER BY s.id''', (year, year, year)).fetchall()
    for town, guild, held, supply, balance, price, facilities in candidates:
        wanted = min(24, facilities * 6)
        bought = min(6, wanted - held, supply - 4, (balance - 24) // price)
        if bought <= 0 or not adjust(db, town, 'fittings', -bought):
            continue
        cost = bought * price
        db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (cost, town))
        db.execute('UPDATE guilds SET treasury=treasury+? WHERE id=?', (cost, guild))
        db.execute('''INSERT INTO civic_repair_reserves VALUES(?,?)
            ON CONFLICT(settlement) DO UPDATE SET fittings=fittings+excluded.fittings''', (town, bought))
        db.execute('INSERT INTO civic_repair_purchases VALUES(?,?,?,?,?)',
                   (town, year, guild, bought, cost))
        record(db, year, 'civic_repair_stocked', None,
               f'Settlement #{town} stocked {bought} fittings for civic maintenance')


def repair(db, year, facility, town, condition, priority=0):
    """Repair.

    Parameters: db, year, facility, town, condition, priority.
    """
    available = db.execute(
        'SELECT fittings FROM civic_repair_reserves WHERE settlement=?', (town,)).fetchone()
    donor = None
    if available is None or available[0] < 3:
        if priority < 90:
            return 0
        source = civic_repair_aid.choose(db, year, town, 3)
        if source is None:
            return 0
        donor = source[0]
    if not db.execute('''UPDATE settlement_economy SET tools=tools-1,treasury=treasury-6
        WHERE settlement=? AND tools>=1 AND treasury>=6''', (town,)).rowcount:
        return 0
    restored = min(100 - condition, 20)
    if donor is None:
        db.execute('UPDATE civic_repair_reserves SET fittings=fittings-3 WHERE settlement=?', (town,))
    db.execute('INSERT INTO civic_maintenance VALUES(?,?,6,1,?)', (facility, year, restored))
    db.execute('INSERT INTO civic_reserve_repairs VALUES(?,?,3)', (facility, year))
    if donor is not None:
        civic_repair_aid.send(db, year, facility, donor, town, 3)
    record(db, year, 'civic_repair_supplied', None,
           f'Facility #{facility} used reserve fittings to recover {restored} condition')
    return restored


def inspect(db, town):
    """Inspect.

    Parameters: db, town.
    """
    row = db.execute(
        'SELECT fittings FROM civic_repair_reserves WHERE settlement=?', (town,)).fetchone()
    if row is None:
        return
    print(f'Civic repair reserve | {row[0]} fittings')
    for year, guild, quantity, cost in db.execute('''SELECT
        year,
        guild,
        fittings,
        funds
    FROM civic_repair_purchases
        WHERE settlement=? ORDER BY year DESC LIMIT 8''', (town,)):
        print(f'  Year {year} | stocked {quantity} from guild #{guild} for {cost} funds')
    for year, facility, quantity, restored in db.execute('''SELECT
        r.year,
        r.facility,
        r.fittings,
        m.restored
    FROM civic_reserve_repairs r JOIN civic_facilities f ON f.id=r.facility
        JOIN civic_maintenance m ON m.facility=r.facility AND m.year=r.year
        WHERE f.settlement=? ORDER BY r.year DESC,r.facility LIMIT 8''', (town,)):
        print(f'  Year {year} | facility #{facility} used {quantity} to recover {restored} condition')
