"""Bounded transport of fictional industrial residue between connected sites."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE pollution_transport_logs(
    id INTEGER PRIMARY KEY,
    year INTEGER NOT NULL,
    route INTEGER NOT NULL REFERENCES trade_routes(id),
    origin_settlement INTEGER NOT NULL REFERENCES settlements(id),
    destination_settlement INTEGER NOT NULL REFERENCES settlements(id),
    source_kind TEXT NOT NULL CHECK(source_kind IN ('alchemy_sludge','forge_ash','qi_exhaust','mixed')),
    load_moved INTEGER NOT NULL CHECK(load_moved BETWEEN 1 AND 12),
    loss_in_transit INTEGER NOT NULL CHECK(loss_in_transit BETWEEN 0 AND 6),
    arrival_load INTEGER NOT NULL CHECK(arrival_load BETWEEN 1 AND 12),
    transport_kind TEXT NOT NULL CHECK(transport_kind IN ('road_runoff','river_drift','sealed_caravan')),
    UNIQUE(year,route)
);
CREATE INDEX pollution_transport_by_destination ON pollution_transport_logs(destination_settlement,year DESC,id DESC);
CREATE INDEX pollution_transport_by_origin ON pollution_transport_logs(origin_settlement,year DESC,id DESC);
CREATE TABLE pollution_transport_losses(
    transfer INTEGER PRIMARY KEY REFERENCES pollution_transport_logs(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    load_lost INTEGER NOT NULL CHECK(load_lost BETWEEN 0 AND 6),
    disposition TEXT NOT NULL CHECK(disposition IN ('contained','roadside_dissipation','riverbank_deposit'))
);
CREATE INDEX pollution_transport_loss_site ON pollution_transport_losses(settlement,year DESC);
"""


def _has_table(db, name):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def step_transport(db, year):
    """Move a capped, deducted residue fraction across each usable route."""
    if not (_has_table(db, 'trade_routes') and _has_table(db, 'ecological_pollution_sites')):
        return
    routes = db.execute(
        '''SELECT r.id,r.origin_site,r.dest_site,r.terrain_kind,r.condition_pct,
                  p.pollution_load,p.source_kind
           FROM trade_routes r JOIN ecological_pollution_sites p ON p.settlement=r.origin_site
           WHERE r.status IN ('open','hazardous') AND p.pollution_load>=20
           ORDER BY p.pollution_load DESC,r.id LIMIT 24'''
    ).fetchall()
    for route, origin, destination, terrain, condition, load, source in routes:
        if db.execute('SELECT 1 FROM pollution_transport_logs WHERE year=? AND route=?', (year, route)).fetchone():
            continue
        moved = min(12, max(1, load // 12))
        loss = min(moved - 1, max(0, (55 - condition) // 18))
        if terrain == 'river_way':
            kind, loss = 'river_drift', min(moved - 1, loss + 1)
        elif condition >= 75:
            kind = 'sealed_caravan'
        else:
            kind = 'road_runoff'
        arrival = moved - loss
        db.execute('''UPDATE ecological_pollution_sites
                      SET pollution_load=max(0,pollution_load-?),updated_year=? WHERE settlement=?''',
                   (moved, year, origin))
        dest = db.execute('SELECT pollution_load,source_kind FROM ecological_pollution_sites WHERE settlement=?',
                          (destination,)).fetchone()
        if dest:
            destination_load, destination_source = dest
            resulting_source = source if destination_load == 0 or destination_source == source else 'mixed'
            db.execute('''UPDATE ecological_pollution_sites
                          SET pollution_load=min(100,pollution_load+?),source_kind=?,updated_year=?
                          WHERE settlement=?''', (arrival, resulting_source, year, destination))
        else:
            status = 'elevated' if arrival >= 20 else 'clean'
            db.execute('''INSERT INTO ecological_pollution_sites
                          (settlement,pollution_load,source_kind,status,updated_year) VALUES(?,?,?,?,?)''',
                       (destination, arrival, source, status, year))
        transfer = db.execute('''INSERT INTO pollution_transport_logs
                      (year,route,origin_settlement,destination_settlement,source_kind,load_moved,
                       loss_in_transit,arrival_load,transport_kind) VALUES(?,?,?,?,?,?,?,?,?)''',
                   (year, route, origin, destination, source, moved, loss, arrival, kind)).lastrowid
        # A transport loss has a location and an explicitly fictional fate.
        # High-condition sealed caravans contain it; otherwise it becomes a
        # local roadside/riverbank residue that can decay and be remediated.
        disposition = ('contained' if kind == 'sealed_caravan' else
                       ('riverbank_deposit' if kind == 'river_drift' else 'roadside_dissipation'))
        db.execute('''INSERT INTO pollution_transport_losses
                      (transfer,settlement,year,load_lost,disposition) VALUES(?,?,?,?,?)''',
                   (transfer, origin, year, loss, disposition))


def step(world, year):
    if rules.get(world.db, 'pollution-transport-enabled'):
        step_transport(world.db, year)


def inspect(db, page=1):
    for lid, year, route, origin, dest, source, moved, lost, arrived, kind in page_rows(
        db, '''SELECT id,year,route,origin_settlement,destination_settlement,source_kind,load_moved,
                      loss_in_transit,arrival_load,transport_kind FROM pollution_transport_logs
               ORDER BY year DESC,id DESC''', (), page):
        print(f'Pollution transfer #{lid} yr {year} | route #{route} #{origin}->#{dest} | '
              f'{source}: {moved} moved, {lost} lost, {arrived} arrived ({kind})')
    for transfer, site, year, load, disposition in page_rows(
        db, '''SELECT transfer,settlement,year,load_lost,disposition FROM pollution_transport_losses
               ORDER BY year DESC,transfer DESC''', (), page):
        print(f'  Transfer #{transfer} loss at site #{site} yr {year}: {load} ({disposition})')
