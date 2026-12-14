"""Year-by-year movement of public-archive folios across allied road networks."""

import json

from mandate_sim.economy.workshops import adjust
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


def network(db, year):
    links = {}
    rows = db.execute('''SELECT r.first,r.second FROM regional_relations r
        JOIN roads d ON d.first=CASE WHEN r.first<r.second THEN r.first ELSE r.second END
          AND d.second=CASE WHEN r.first<r.second THEN r.second ELSE r.first END
        WHERE r.pact_since IS NOT NULL AND coalesce(d.blocked_until,0)<?
          AND d.condition>=15 ORDER BY r.first,r.second''', (year,))
    for first, second in rows:
        links.setdefault(first, []).append(second)
        links.setdefault(second, []).append(first)
    return links


def route(links, start, destination, max_hops=4):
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
    db.execute('INSERT INTO archive_route_plans VALUES(?,?,1,0,?)',
               (agreement, json.dumps(path, separators=(',', ':')), year))


def advance(db, year):
    links = network(db, year)
    plans = db.execute('''SELECT p.agreement,p.path,p.next_hop,p.stalled,
            x.source,x.destination,x.folio,x.fee,
            a.settlement,b.settlement,a.closed,b.closed,
            f.technique,f.expires,f.condition
        FROM archive_route_plans p JOIN archive_copy_agreements x ON x.id=p.agreement
        JOIN libraries a ON a.id=x.source JOIN libraries b ON b.id=x.destination
        JOIN folios f ON f.id=x.folio
        WHERE x.delivered IS NULL AND p.created<? ORDER BY p.agreement''', (year,)).fetchall()
    for (agreement, encoded, next_hop, stalled, source, destination, folio, fee,
         origin, target, origin_closed, target_closed, technique, expiry, condition) in plans:
        path = json.loads(encoded)
        if len(path) < 2 or next_hop >= len(path):
            _fail(db, year, agreement, target, fee, 'invalid route record')
            continue
        edge = path[next_hop-1], path[next_hop]
        if edge[1] not in links.get(edge[0], ()):
            stalled += 1
            db.execute('UPDATE archive_route_plans SET stalled=? WHERE agreement=?',
                       (stalled, agreement))
            if stalled >= 4:
                _fail(db, year, agreement, target, fee, 'route remained closed')
            continue
        next_hop += 1
        if next_hop < len(path):
            db.execute('UPDATE archive_route_plans SET next_hop=?,stalled=0 WHERE agreement=?',
                       (next_hop, agreement))
            continue
        if origin_closed is not None or target_closed is not None or expiry < year or condition < 15:
            _fail(db, year, agreement, target, fee, 'source or destination copy unavailable')
            continue
        if not adjust(db, target, 'paper', -1):
            stalled += 1
            db.execute('UPDATE archive_route_plans SET next_hop=?,stalled=? WHERE agreement=?',
                       (next_hop-1, stalled, agreement))
            if stalled >= 4:
                _fail(db, year, agreement, target, fee, 'destination lacked copying paper')
            continue
        copied = db.execute('''INSERT INTO folios(library,technique,parent_folio,copied,expires,condition)
            VALUES(?,?,?,?,?,?)''',
            (destination, technique, folio, year, year+max(12,34-2*(len(path)-2)),
             max(40,88-8*(len(path)-2)))).lastrowid
        db.execute('UPDATE archive_copy_agreements SET delivered=? WHERE id=?', (year, agreement))
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (fee, origin))
        record(db, year, 'archive_exchange', None,
               f'Public folio #{copied} reached library #{destination} after {len(path)-1} road legs')


def _fail(db, year, agreement, target, fee, reason):
    db.execute('UPDATE archive_copy_agreements SET delivered=? WHERE id=?', (year, agreement))
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (fee, target))
    record(db, year, 'archive_exchange_failed', None,
           f'Archive courier agreement #{agreement} failed: {reason}; destination fee refunded')


def inspect(db, settlement):
    rows = db.execute('''SELECT p.agreement,p.path,p.next_hop,p.stalled,x.fee,x.delivered,
            f.technique,a.settlement,b.settlement
        FROM archive_route_plans p JOIN archive_copy_agreements x ON x.id=p.agreement
        JOIN libraries a ON a.id=x.source JOIN libraries b ON b.id=x.destination
        JOIN folios f ON f.id=x.folio
        WHERE a.settlement=? OR b.settlement=? ORDER BY x.signed DESC,p.agreement DESC LIMIT 20''',
        (settlement,settlement)).fetchall()
    if rows:
        print('Archive courier routes:')
    for agreement,encoded,next_hop,stalled,fee,delivered,technique,origin,target in rows:
        path=json.loads(encoded)
        route_text=' -> '.join(f'#{town}' for town in path)
        state=f'delivered {delivered}' if delivered is not None else f'in transit, next leg {next_hop}/{len(path)-1}'
        if stalled:
            state+=f', stalled {stalled} year(s)'
        print(f'  Agreement #{agreement}, technique #{technique} | {route_text} | {state} | escrow {fee}')
