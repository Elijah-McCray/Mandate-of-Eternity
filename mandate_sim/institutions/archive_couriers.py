"""Year-by-year movement of public-archive folios across allied road networks."""

import json

from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import labor_capacity
from mandate_sim.runtime import tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE archive_route_plans(
    agreement INTEGER PRIMARY KEY REFERENCES archive_copy_agreements(id),
    path TEXT NOT NULL,
    next_hop INTEGER NOT NULL CHECK(next_hop>=1),
    stalled INTEGER NOT NULL DEFAULT 0 CHECK(stalled BETWEEN 0 AND 4),
    created INTEGER NOT NULL
);
CREATE INDEX archive_route_progress ON archive_route_plans(next_hop,stalled,agreement);
"""


OUTCOME_SCHEMA = """
CREATE TABLE archive_exchange_outcomes(
    agreement INTEGER PRIMARY KEY REFERENCES archive_copy_agreements(id),
    event INTEGER NOT NULL UNIQUE REFERENCES events(id), year INTEGER NOT NULL,
    copy INTEGER UNIQUE REFERENCES folios(id), copyist INTEGER REFERENCES people(id),
    reason TEXT NOT NULL, CHECK((copy IS NULL)=(copyist IS NULL))
);
CREATE TABLE archive_exchange_steps(
    agreement INTEGER NOT NULL REFERENCES archive_copy_agreements(id),
    year INTEGER NOT NULL, origin INTEGER NOT NULL REFERENCES settlements(id),
    target INTEGER NOT NULL REFERENCES settlements(id), result TEXT NOT NULL,
    PRIMARY KEY(agreement,year)
);
CREATE INDEX archive_source_commitments ON archive_copy_agreements(folio) WHERE delivered IS NULL;
"""


def receive_copy(db, year, agreement, destination, target, origin, fee, folio, technique, hops):
    """Receive copy.

    Parameters: db, year, agreement, destination, target, origin, fee, folio, technique, hops.
    """
    keeper = db.execute('SELECT archivist FROM libraries WHERE id=? AND closed IS NULL',
                        (destination,)).fetchone()
    if (not keeper or tasks.obstacle(db, keeper[0], target) or
            not labor_capacity.service_slots(db, year, keeper, 'archive services', 4)):
        return 'destination lacked a copyist'
    if not adjust(db, target, 'paper', -1):
        return 'destination lacked copying paper'
    labor_capacity.record_service(
        db, year, keeper[0], 'archive services', 'archive exchange', agreement)
    copied = db.execute('''INSERT INTO folios(library,technique,parent_folio,copied,expires,condition)
        VALUES(?,?,?,?,?,?)''', (destination, technique, folio, year, year + max(12, 34 - 2 * (hops - 1)),
                                 max(40, 88 - 8 * (hops - 1)))).lastrowid
    db.execute('UPDATE archive_copy_agreements SET delivered=? WHERE id=?', (year, agreement))
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (fee, origin))
    event = record(db, year, 'archive_exchange', keeper[0],
                   f'Agreement #{agreement} delivered folio #{copied} from #{folio} after {hops} road legs')
    db.execute("INSERT INTO archive_exchange_outcomes VALUES(?,?,?,?,?,'delivered')",
               (agreement, event, year, copied, keeper[0]))
    return None


def network(db, year):
    """Network.

    Parameters: db, year.
    """
    links = {}
    rows = db.execute('''SELECT
        r.first,
        r.second
    FROM regional_relations r
        JOIN roads d ON d.first=CASE WHEN r.first<r.second THEN r.first ELSE r.second END
          AND d.second=CASE WHEN r.first<r.second THEN r.second ELSE r.first END
        WHERE r.pact_since IS NOT NULL AND coalesce(d.blocked_until,0)<?
          AND d.condition>=15 ORDER BY r.first,r.second''', (year,))
    for first, second in rows:
        links.setdefault(first, []).append(second)
        links.setdefault(second, []).append(first)
    return links


def route(links, start, destination, max_hops=4):
    """Route.

    Parameters: links, start, destination, max_hops.
    """
    if start == destination:
        return [start]
    frontier = [(start,)]
    seen = {start}
    while frontier:
        path = frontier.pop(0)
        if len(path) > max_hops:
            continue
        for town in links.get(path[-1], ()):
            if town in path:
                continue
            candidate = path + (town,)
            if town == destination:
                return list(candidate)
            if town not in seen:
                seen.add(town)
                frontier.append(candidate)
    return None


def schedule(db, agreement, path, year):
    """Schedule.

    Parameters: db, agreement, path, year.
    """
    db.execute('INSERT INTO archive_route_plans VALUES(?,?,1,0,?)',
               (agreement, json.dumps(path, separators=(',', ':')), year))


def advance(db, year):
    """Advance.

    Parameters: db, year.
    """
    links = network(db, year)
    plans = db.execute('''SELECT
        p.agreement,
        p.path,
        p.next_hop,
        p.stalled,
        x.source,
        x.destination,
        x.folio,
        x.fee,
        a.settlement,
        b.settlement,
        a.closed,
        b.closed,
        f.technique,
        f.expires,
        f.condition
    FROM archive_route_plans p JOIN archive_copy_agreements x ON x.id=p.agreement
        JOIN libraries a ON a.id=x.source JOIN libraries b ON b.id=x.destination
        JOIN folios f ON f.id=x.folio
        WHERE x.delivered IS NULL AND p.created<? AND NOT EXISTS(
            SELECT 1 FROM archive_exchange_steps s WHERE s.agreement=p.agreement AND s.year=?)
        ORDER BY p.agreement''', (year, year)).fetchall()
    for (agreement, encoded, next_hop, stalled, source, destination, folio, fee,
         origin, target, origin_closed, target_closed, technique, expiry, condition) in plans:
        path = json.loads(encoded)
        if (not isinstance(path, list) or len(path) < 2 or not 1 <= next_hop < len(path) or
                path[0] != origin or path[-1] != target or any(type(node) is not int for node in path)):
            raise ValueError(f'Invalid archive route for agreement #{agreement}')
        edge = path[next_hop - 1], path[next_hop]
        if (origin_closed is not None or target_closed is not None or expiry < year or condition < 15 or
                db.execute('SELECT 1 FROM folio_loans WHERE folio=? AND closed IS NULL', (folio,)).fetchone()):
            _fail(db, year, agreement, target, fee, 'source or destination copy unavailable')
            continue
        if edge[1] not in links.get(edge[0], ()):
            db.execute("INSERT INTO archive_exchange_steps VALUES(?,?,?,?,'route blocked')",
                       (agreement, year, *edge))
            stalled += 1
            db.execute('UPDATE archive_route_plans SET stalled=? WHERE agreement=?',
                       (stalled, agreement))
            if stalled >= 4:
                _fail(db, year, agreement, target, fee, 'route remained closed')
            continue
        next_hop += 1
        if next_hop < len(path):
            db.execute("INSERT INTO archive_exchange_steps VALUES(?,?,?,?,'advanced')",
                       (agreement, year, *edge))
            db.execute('UPDATE archive_route_plans SET next_hop=?,stalled=0 WHERE agreement=?',
                       (next_hop, agreement))
            continue
        reason = receive_copy(db, year, agreement, destination, target,
                              origin, fee, folio, technique, len(path) - 1)
        db.execute('INSERT INTO archive_exchange_steps VALUES(?,?,?,?,?)',
                   (agreement, year, *edge, reason or 'delivered'))
        if reason:
            stalled += 1
            db.execute('UPDATE archive_route_plans SET next_hop=?,stalled=? WHERE agreement=?',
                       (next_hop - 1, stalled, agreement))
            if stalled >= 4:
                _fail(db, year, agreement, target, fee, reason)


def _fail(db, year, agreement, target, fee, reason):
    """Fail.

    Parameters: db, year, agreement, target, fee, reason.
    """
    db.execute('UPDATE archive_copy_agreements SET delivered=? WHERE id=?', (year, agreement))
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (fee, target))
    event = record(db, year, 'archive_exchange_failed', None,
                   f'Archive courier agreement #{agreement} failed: {reason}; destination fee refunded')
    db.execute('INSERT INTO archive_exchange_outcomes VALUES(?,?,?,NULL,NULL,?)',
               (agreement, event, year, reason))


def history(db, agreement, page=1):
    """History.

    Parameters: db, agreement, page.
    """
    outcome = db.execute("""SELECT
        event,
        year,
        copy,
        copyist,
        reason
    FROM archive_exchange_outcomes
        WHERE agreement=?""", (agreement,)).fetchone()
    if outcome:
        event, year, copy, copyist, reason = outcome
        status = f'folio #{copy} by #{copyist}' if copy else f'refunded | {reason}'
        print(f'Year {year} | event #{event} | {status}')
    for year, origin, target, result in page_rows(db, """SELECT year,origin,target,result
            FROM archive_exchange_steps WHERE agreement=? ORDER BY year DESC""", (agreement,), page):
        print(f'Year {year} | settlement #{origin} to #{target} | {result}')


def inspect(db, settlement):
    """Inspect.

    Parameters: db, settlement.
    """
    rows = db.execute('''SELECT
        p.agreement,
        p.path,
        p.next_hop,
        p.stalled,
        x.fee,
        x.delivered,
        f.technique,
        a.settlement,
        b.settlement
    FROM archive_route_plans p JOIN archive_copy_agreements x ON x.id=p.agreement
        JOIN libraries a ON a.id=x.source JOIN libraries b ON b.id=x.destination
        JOIN folios f ON f.id=x.folio
        WHERE a.settlement=? OR b.settlement=? ORDER BY x.signed DESC,p.agreement DESC LIMIT 20''',
                      (settlement, settlement)).fetchall()
    if rows:
        print('Archive courier routes:')
    for agreement, encoded, next_hop, stalled, fee, delivered, technique, origin, target in rows:
        path = json.loads(encoded)
        route_text = ' -> '.join(f'#{town}' for town in path)
        state = f'in transit, next leg {next_hop}/{len(path)-1}'
        if delivered is not None:
            outcome = db.execute('SELECT copy,reason FROM archive_exchange_outcomes WHERE agreement=?',
                                 (agreement,)).fetchone()
            state = f'closed {delivered}, outcome not recorded'
            if outcome:
                state = (f'delivered {delivered}, folio #{outcome[0]}' if outcome[0] else
                         f'refunded {delivered}, {outcome[1]}')
        if stalled:
            state += f', stalled {stalled} year(s)'
        print(
            f'  Agreement #{agreement}, technique #{technique} | {route_text} | {state} | escrow {fee}')
