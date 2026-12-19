"""Multi-town freight contracts with reserved cargo, escrow, and route delays."""

from collections import deque
from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.economy.ferries import pass_through
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE caravan_contracts(
    id INTEGER PRIMARY KEY, buyer INTEGER NOT NULL REFERENCES settlements(id),
    seller INTEGER NOT NULL REFERENCES settlements(id),
    resource TEXT NOT NULL CHECK(resource IN ('ore','tools','medicine')),
    quantity INTEGER NOT NULL CHECK(quantity>0), escrow INTEGER NOT NULL CHECK(escrow>=0),
    departed INTEGER NOT NULL, next_leg INTEGER NOT NULL, position INTEGER NOT NULL DEFAULT 0,
    delays INTEGER NOT NULL DEFAULT 0, closed INTEGER,
    state TEXT NOT NULL CHECK(state IN ('traveling','delivered','returned')),
    CHECK(buyer<>seller),
    CHECK((state='traveling' AND closed IS NULL) OR (state<>'traveling' AND closed IS NOT NULL))
);
CREATE UNIQUE INDEX open_freight_contract ON caravan_contracts(buyer,seller,resource) WHERE closed IS NULL;
CREATE INDEX next_caravan_leg ON caravan_contracts(next_leg,id) WHERE closed IS NULL;
CREATE TABLE caravan_route(
    contract INTEGER NOT NULL REFERENCES caravan_contracts(id), ordinal INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id), PRIMARY KEY(contract,ordinal)
);
CREATE TABLE caravan_stops(
    id INTEGER PRIMARY KEY, contract INTEGER NOT NULL REFERENCES caravan_contracts(id),
    year INTEGER NOT NULL, settlement INTEGER NOT NULL REFERENCES settlements(id),
    event TEXT NOT NULL
);
CREATE INDEX stops_for_contract ON caravan_stops(contract,year,id);
"""


@dataclass(frozen=True)
class Freight:
    """Freight data and behavior."""
    name: str
    table: str
    column: str
    unit_price: int


FREIGHT = {
    entry.name: entry for entry in (
        Freight('ore', 'settlement_economy', 'ore', 2),
        Freight('tools', 'settlement_economy', 'tools', 4),
        Freight('medicine', 'medicine_stock', 'doses', 3),
    )
}


def adjust_stock(db, sid, freight, adjustment):
    # Table and column identifiers come only from the fixed Freight catalog.
    """Adjust stock.

    Parameters: db, sid, freight, adjustment.
    """
    command = f'''UPDATE {freight.table} SET {freight.column}={freight.column}+?
        WHERE settlement=? AND {freight.column}+?>=0'''
    return db.execute(command, (adjustment, sid, adjustment)).rowcount == 1


def treaty_network(db):
    """Treaty network.

    Parameters: db.
    """
    graph = {}
    for first, second in db.execute('''SELECT
        first,
        second
    FROM regional_relations
        WHERE pact_since IS NOT NULL AND trust>=55 ORDER BY first,second'''):
        graph.setdefault(first, set()).add(second)
        graph.setdefault(second, set()).add(first)
    return graph


def possible_routes(graph, origin, limit=5):
    """Possible routes.

    Parameters: graph, origin, limit.
    """
    routes = {}
    queue = deque([(origin,)])
    visited = {origin}
    while queue:
        route = queue.popleft()
        if len(route) > limit:
            continue
        for neighbor in sorted(graph.get(route[-1], ())):
            if neighbor in visited:
                continue
            visited.add(neighbor)
            viable = (*route, neighbor)
            if len(viable) >= 3:
                routes[neighbor] = viable
            queue.append(viable)
    return routes


def shipping_balances(db):
    """Shipping balances.

    Parameters: db.
    """
    return {
        sid: (pop, shortage, ore, tools, doses, treasury, policy)
        for sid, pop, shortage, ore, tools, doses, treasury, policy in db.execute('''SELECT
            s.id,
            s.population,
            s.shortage,
            e.ore,
            e.tools,
            m.doses,
            e.treasury,
            c.policy
        FROM settlements s JOIN settlement_economy e ON e.settlement=s.id
            JOIN medicine_stock m ON m.settlement=s.id JOIN councils c ON c.settlement=s.id
            WHERE c.leader IS NOT NULL AND s.population>=50 ORDER BY s.id''')
    }


def supply_targets(town):
    """Supply targets.

    Parameters: town.
    """
    pop, shortage, _, _, _, _, policy = town
    return {
        'ore': max(6, pop // 10),
        'tools': max(5, pop // 20),
        'medicine': max(5, pop // (10 if shortage or policy == 'clinics' else 28)),
    }


def stocks(town):
    """Stocks.

    Parameters: town.
    """
    _, _, ore, tools, doses, _, _ = town
    return {'ore': ore, 'tools': tools, 'medicine': doses}


def launch(db, year):
    """Launch.

    Parameters: db, year.
    """
    graph = treaty_network(db)
    if not graph:
        return
    balances = shipping_balances(db)
    reserves = {sid: stocks(town) for sid, town in balances.items()}
    targets = {sid: supply_targets(town) for sid, town in balances.items()}
    money = {sid: town[5] for sid, town in balances.items()}
    occupied = {(buyer, seller, resource) for buyer, seller, resource in db.execute(
        'SELECT buyer,seller,resource FROM caravan_contracts WHERE closed IS NULL')}
    for buyer, town in balances.items():
        if not money[buyer] or (buyer + year) % 3:
            continue
        routes = possible_routes(graph, buyer)
        for name in ('medicine', 'tools', 'ore'):
            freight = FREIGHT[name]
            deficit = targets[buyer][name] - reserves[buyer][name]
            if deficit < 5:
                continue
            suppliers = [
                sid for sid in routes if sid in balances and not balances[sid][1] and
                reserves[sid][name] - targets[sid][name] >= 5 and
                (buyer, sid, name) not in occupied
            ]
            if not suppliers:
                continue
            seller = min(suppliers, key=lambda sid: (len(routes[sid]), -reserves[sid][name], sid))
            price = freight.unit_price + len(routes[seller]) - 3
            quantity = min(deficit, reserves[seller][name] - targets[seller][name],
                           money[buyer] // price, max(6, town[0] // 15))
            if quantity < 5:
                continue
            escrow = quantity * price
            contract = dispatch(db, year, buyer, seller, freight, quantity,
                                escrow, tuple(reversed(routes[seller])))
            if contract:
                money[buyer] -= escrow
                reserves[seller][name] -= quantity
                occupied.add((buyer, seller, name))
                break


def dispatch(db, year, buyer, seller, freight, quantity, escrow, route):
    """Dispatch.

    Parameters: db, year, buyer, seller, freight, quantity, escrow, route.
    """
    paid = db.execute('''UPDATE settlement_economy SET treasury=treasury-?
        WHERE settlement=? AND treasury>=?''', (escrow, buyer, escrow)).rowcount
    if not paid:
        return None
    if not adjust_stock(db, seller, freight, -quantity):
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (escrow, buyer))
        return None
    cid = db.execute('''INSERT INTO caravan_contracts(buyer,seller,resource,quantity,escrow,departed,next_leg,state)
        VALUES(?,?,?,?,?,?,?,'traveling')''', (buyer, seller, freight.name, quantity, escrow, year, year + 1)).lastrowid
    db.executemany('INSERT INTO caravan_route VALUES(?,?,?)', ((cid, i, sid)
                   for i, sid in enumerate(route)))
    stop(db, year, cid, seller, 'departed')
    record(db, year, 'caravan_departed', None,
           f'Caravan #{cid} left settlement #{seller} for #{buyer} with {quantity} {freight.name}')
    return cid


def stop(db, year, cid, sid, event):
    """Stop.

    Parameters: db, year, cid, sid, event.
    """
    db.execute('INSERT INTO caravan_stops(contract,year,settlement,event) VALUES(?,?,?,?)',
               (cid, year, sid, event))


def finish(db, year, cid, origin, recipient, freight, quantity, escrow, state):
    """Finish.

    Parameters: db, year, cid, origin, recipient, freight, quantity, escrow, state.
    """
    delivered = state == 'delivered'
    stock_destination, payment_destination = (
        recipient, origin) if delivered else (origin, recipient)
    if not adjust_stock(db, stock_destination, freight, quantity):
        raise ValueError(f'Missing cargo account for settlement #{stock_destination}.')
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
               (escrow, payment_destination))
    db.execute('UPDATE caravan_contracts SET state=?,closed=? WHERE id=?', (state, year, cid))
    stop(db, year, cid, stock_destination, state)
    record(db, year, f'caravan_{state}', None,
           f'Caravan #{cid} {state} {quantity} {freight.name} to settlement #{stock_destination}')


def advance(world, year):
    """Advance.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    due = db.execute('''SELECT
        id,
        buyer,
        seller,
        resource,
        quantity,
        escrow,
        position,
        delays
    FROM caravan_contracts WHERE closed IS NULL AND next_leg<=? ORDER BY id''', (year,)).fetchall()
    for cid, buyer, seller, name, quantity, escrow, position, delays in due:
        leg = db.execute('''SELECT a.settlement,b.settlement,t.shortage,t.population,c.policy,coalesce(f.condition,0),
            coalesce(r.condition,50),coalesce(r.blocked_until,0)
            FROM caravan_route a JOIN caravan_route b ON b.contract=a.contract AND b.ordinal=a.ordinal+1
            JOIN settlements t ON t.id=b.settlement JOIN councils c ON c.settlement=b.settlement
            LEFT JOIN civic_facilities f ON f.settlement=t.id AND f.building='Waystation' AND f.closed IS NULL
            LEFT JOIN roads r ON r.first=min(a.settlement,b.settlement) AND r.second=max(a.settlement,b.settlement)
            WHERE a.contract=? AND a.ordinal=?''', (cid, position)).fetchone()
        if leg is None:
            finish(db, year, cid, seller, buyer, FREIGHT[name], quantity, escrow, 'returned')
            continue
        current, destination, shortage, pop, policy, waystation, road, blocked = leg
        pact = db.execute('''SELECT pact_since FROM regional_relations WHERE first=? AND second=?''',
                          tuple(sorted((current, destination)))).fetchone()
        interrupted = not pact or pact[0] is None
        if road < 25 and waystation < 40:
            interrupted |= rng_for(seed, 'slow-route', cid, year).randrange(3) == 0
        if shortage > pop // 12 and policy != 'roads' and waystation < 40:
            interrupted |= rng_for(seed, 'road', cid, year).randrange(3) != 0
        if not interrupted and blocked >= year:
            interrupted = not pass_through(
                db, year, current, destination, 'caravan', cid, max(2, quantity // 3))
        if interrupted:
            if delays >= 2:
                finish(db, year, cid, seller, buyer, FREIGHT[name], quantity, escrow, 'returned')
            else:
                db.execute(
                    'UPDATE caravan_contracts SET delays=delays+1,next_leg=? WHERE id=?', (year + 1, cid))
                stop(db, year, cid, current, 'delayed')
            continue
        db.execute('UPDATE caravan_contracts SET position=position+1,next_leg=? WHERE id=?', (year + 1, cid))
        if destination == buyer:
            finish(db, year, cid, seller, buyer, FREIGHT[name], quantity, escrow, 'delivered')
        else:
            stop(db, year, cid, destination, 'arrived')


def inspect(db, cid=None):
    """Inspect.

    Parameters: db, cid.
    """
    for identity, buyer, seller, resource, quantity, escrow, departed, state in db.execute('''SELECT
        id,
        buyer,
        seller,
        resource,
        quantity,
        escrow,
        departed,
        state
    FROM caravan_contracts
        WHERE (? IS NULL OR id=?) ORDER BY departed DESC,id DESC LIMIT 40''', (cid, cid)):
        print(f'Caravan #{identity} | #{seller} to #{buyer} | {quantity} {resource} | escrow {escrow} '
              f'| departed {departed} | {state}')
    if cid is not None:
        route = [f'#{sid}' for (sid,) in db.execute(
            'SELECT settlement FROM caravan_route WHERE contract=? ORDER BY ordinal', (cid,))]
        if route:
            print('Route', ' -> '.join(route))
        for year, home, event in db.execute('''SELECT
            year,
            settlement,
            event
        FROM caravan_stops WHERE contract=?
                ORDER BY year,id''', (cid,)):
            print(f'Year {year} | settlement #{home} | {event}')
