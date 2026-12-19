"""Advance grain purchases with reserved stock, road checks, spoilage and escrow."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE grain_contracts(
    id INTEGER PRIMARY KEY, buyer INTEGER NOT NULL REFERENCES settlements(id),
    seller INTEGER NOT NULL REFERENCES settlements(id),
    signed INTEGER NOT NULL, due INTEGER NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
    unit_price INTEGER NOT NULL CHECK(unit_price>0), escrow INTEGER NOT NULL CHECK(escrow>=0),
    spoiled INTEGER NOT NULL DEFAULT 0 CHECK(spoiled BETWEEN 0 AND quantity),
    delivered INTEGER NOT NULL DEFAULT 0 CHECK(delivered BETWEEN 0 AND quantity),
    returned INTEGER NOT NULL DEFAULT 0 CHECK(returned BETWEEN 0 AND quantity),
    delay INTEGER NOT NULL DEFAULT 0 CHECK(delay>=0),
    closed INTEGER, outcome TEXT CHECK(outcome IN ('delivered','cancelled')),
    CHECK(buyer<>seller), CHECK(due>signed), CHECK((outcome IS NULL)=(closed IS NULL)),
    CHECK(escrow=CASE WHEN closed IS NULL THEN quantity*unit_price ELSE 0 END),
    CHECK(delivered+returned+spoiled<=quantity),
    CHECK(closed IS NULL OR delivered+returned+spoiled=quantity)
);
CREATE UNIQUE INDEX outstanding_grain_buy ON grain_contracts(buyer) WHERE closed IS NULL;
CREATE INDEX outstanding_grain_schedule ON grain_contracts(due,id) WHERE closed IS NULL;
CREATE INDEX grain_sales_by_town ON grain_contracts(seller,signed);
CREATE TABLE grain_contract_delays(
    contract INTEGER NOT NULL REFERENCES grain_contracts(id), year INTEGER NOT NULL,
    spoiled INTEGER NOT NULL CHECK(spoiled>=0), reason TEXT NOT NULL,
    PRIMARY KEY(contract,year)
);
"""


@dataclass(frozen=True)
class Quote:
    """Quote data and behavior."""
    seller: int
    amount: int
    unit_price: int
    condition: int


def buyers(db, year):
    """Buyers.

    Parameters: db, year.
    """
    return db.execute('''SELECT s.id,s.population,e.treasury,s.food,b.capacity,
        coalesce((SELECT sum(g.remaining) FROM grain_lots g WHERE g.bank=s.id AND g.remaining>0),0)
        FROM settlements s JOIN grain_banks b ON b.settlement=s.id
        JOIN settlement_economy e ON e.settlement=s.id
        WHERE s.population>=100 AND e.treasury>=24 AND s.food<s.population/4
          AND (s.shortage>0 OR EXISTS (SELECT 1 FROM settlement_years y WHERE y.settlement=s.id
                AND y.year>=?-5 AND y.shortage>0))
          AND NOT EXISTS (SELECT 1 FROM grain_contracts c WHERE c.buyer=s.id AND c.closed IS NULL)
        ORDER BY s.shortage DESC,s.id''', (year,)).fetchall()


def quotes(db, year, buyer, desired, funds):
    """Quotes.

    Parameters: db, year, buyer, desired, funds.
    """
    routes = db.execute('''WITH neighbors AS (
        SELECT CASE WHEN first=? THEN second ELSE first END seller,first,second,condition
        FROM roads WHERE (first=? OR second=?) AND opened<=? AND blocked_until<? AND condition>=45
    )
    SELECT n.seller,n.condition,s.food,s.population,
        CASE WHEN r.pact_since IS NOT NULL THEN 1 ELSE 0 END preferred
    FROM neighbors n JOIN settlements s ON s.id=n.seller
    LEFT JOIN regional_relations r ON r.first=n.first AND r.second=n.second
    WHERE s.shortage=0 AND s.population>=50
      AND (r.pact_since IS NOT NULL OR r.trust>=45)
      AND NOT EXISTS (SELECT 1 FROM disasters d WHERE d.settlement=s.id AND d.resolved IS NULL)
    ORDER BY n.seller''', (buyer, buyer, buyer, year, year))
    for seller, condition, food, population, preferred in routes:
        price = 1 if preferred and food >= population // 2 else 2
        quantity = min(desired, funds // price, condition, food - population // 3)
        if quantity >= 4:
            yield Quote(seller, quantity, price, condition)


def reserve(db, year, buyer, quote):
    """Reserve.

    Parameters: db, year, buyer, quote.
    """
    escrow = quote.amount * quote.unit_price
    db.execute('UPDATE settlements SET food=food-? WHERE id=?', (quote.amount, quote.seller))
    db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (escrow, buyer))
    identity = db.execute('''INSERT INTO grain_contracts(buyer,seller,signed,due,quantity,unit_price,escrow)
        VALUES(?,?,?,?,?,?,?)''', (buyer, quote.seller, year, year + 1, quote.amount, quote.unit_price, escrow)).lastrowid
    record(db, year, 'grain_contract_signed', None,
           f'Grain contract #{identity} reserved {quote.amount} grain from #{quote.seller} for #{buyer}')


def commission(db, year):
    """Commission.

    Parameters: db, year.
    """
    for buyer, population, funds, food, capacity, reserves in buyers(db, year):
        desired = min(population // 8, capacity - reserves,
                      max(0, population // 4 - food - reserves))
        if desired < 4:
            continue
        quote = min(quotes(db, year, buyer, desired, funds - 12),
                    key=lambda offer: (-offer.amount, offer.unit_price, -offer.condition, offer.seller), default=None)
        if quote is not None:
            reserve(db, year, buyer, quote)


def route_delay(condition, blocked, year, storm):
    """Route delay.

    Parameters: condition, blocked, year, storm.
    """
    if condition is None:
        return 'route gone'
    if blocked >= year or condition < 30:
        return 'road closed'
    if storm:
        return 'unsafe loading or arrival'
    return None


def detain(db, year, contract, grain, reason):
    """Detain.

    Parameters: db, year, contract, grain, reason.
    """
    waste = min(grain, max(1, grain // 12))
    db.execute('''UPDATE grain_contracts SET due=?,delay=delay+1,spoiled=spoiled+? WHERE id=?''',
               (year + 1, waste, contract))
    db.execute('INSERT INTO grain_contract_delays VALUES(?,?,?,?)', (contract, year, waste, reason))
    return grain - waste


def settle(db, year, contract, buyer, seller, grain, price, escrow, cancelled):
    """Settle.

    Parameters: db, year, contract, buyer, seller, grain, price, escrow, cancelled.
    """
    custody = seller if cancelled else buyer
    payment = 0 if cancelled else grain * price
    db.execute('UPDATE settlements SET food=food+? WHERE id=?', (grain, custody))
    db.executemany('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                   ((payment, seller), (escrow - payment, buyer)))
    outcome = 'cancelled' if cancelled else 'delivered'
    db.execute('''UPDATE grain_contracts SET delivered=?,returned=?,outcome=?,closed=?,escrow=0 WHERE id=?''',
               (0 if cancelled else grain, grain if cancelled else 0, outcome, year, contract))
    record(db, year, 'grain_contract_' + outcome, None,
           f'Grain contract #{contract} {outcome} with {grain} surviving grain sent to settlement #{custody}')


def advance(db, year):
    """Advance.

    Parameters: db, year.
    """
    deliveries = db.execute('''SELECT c.id,c.buyer,c.seller,c.quantity-c.spoiled,c.unit_price,
        c.escrow,c.delay,r.condition,r.blocked_until,EXISTS (
            SELECT 1 FROM disasters d WHERE d.settlement IN (c.buyer,c.seller)
                AND d.resolved IS NULL AND d.kind IN ('flood','wildfire') AND d.intensity>=55)
        FROM grain_contracts c LEFT JOIN roads r ON r.first=min(c.buyer,c.seller) AND r.second=max(c.buyer,c.seller)
        WHERE c.closed IS NULL AND c.due<=? ORDER BY c.due,c.id''', (year,)).fetchall()
    for identity, buyer, seller, grain, price, escrow, delay, condition, blocked, storm in deliveries:
        reason = route_delay(condition, blocked, year, storm)
        if reason is None:
            settle(db, year, identity, buyer, seller, grain, price, escrow, False)
        else:
            grain = detain(db, year, identity, grain, reason)
            if delay >= 1 or not grain:
                settle(db, year, identity, buyer, seller, grain, price, escrow, True)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for identity, buyer, seller, signed, due, quantity, price, escrow, spoiled, delivered, returned, outcome in db.execute('''SELECT
        id,
        buyer,
        seller,
        signed,
        due,
        quantity,
        unit_price,
        escrow,
        spoiled,
        delivered,
        returned,
        outcome
    FROM grain_contracts WHERE buyer=? OR seller=? ORDER BY signed DESC,id DESC LIMIT 25''', (sid, sid)):
        status = f'due {due}, {escrow} held' if outcome is None else f'{outcome}, {delivered} delivered, {returned} returned'
        print(f'#{identity} | #{seller} to #{buyer} | signed {signed} | {quantity} grain at {price} each'
              f' | {spoiled} spoiled | {status}')
        for year, waste, reason in db.execute('''SELECT
            year,
            spoiled,
            reason
        FROM grain_contract_delays
            WHERE contract=? ORDER BY year''', (identity,)):
            print(f'  Year {year} | {reason} | {waste} grain spoiled')
