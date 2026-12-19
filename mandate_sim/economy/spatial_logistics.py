"""Spatial storage vaults, relay arrays and supernatural logistics infrastructure.

Implements Section 106 of the Mandate of Eternity specification:
- Constructed spatial relay nodes linking prosperous high-qi settlements
- Energy/coin upkeep, capacity limits, wear, and maintenance logs
- Inter-settlement priority transfers of emergency grain or ore with recorded loss
- Clean degradation when ambient qi or treasury cannot sustain spatial stability
- Paginated observer inspection for nodes and relay transfers
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE spatial_nodes(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    builder INTEGER NOT NULL REFERENCES people(id),
    tier INTEGER NOT NULL CHECK(tier BETWEEN 1 AND 4),
    capacity INTEGER NOT NULL CHECK(capacity>0),
    stability INTEGER NOT NULL CHECK(stability BETWEEN 0 AND 100),
    upkeep_cost INTEGER NOT NULL CHECK(upkeep_cost>0),
    built_year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','degraded','offline'))
);
CREATE TABLE spatial_transfers(
    id INTEGER PRIMARY KEY,
    year INTEGER NOT NULL,
    origin_node INTEGER NOT NULL REFERENCES spatial_nodes(id),
    dest_node INTEGER NOT NULL REFERENCES spatial_nodes(id),
    cargo TEXT NOT NULL CHECK(cargo IN ('food','ore','tools')),
    units INTEGER NOT NULL CHECK(units>0),
    loss_units INTEGER NOT NULL DEFAULT 0 CHECK(loss_units>=0),
    fee INTEGER NOT NULL CHECK(fee>=0),
    status TEXT NOT NULL CHECK(status IN ('delivered','partial','failed')),
    CHECK(origin_node<>dest_node)
);
CREATE INDEX spatial_transfers_by_year ON spatial_transfers(year DESC,id DESC);
CREATE TABLE spatial_route_permissions(
    origin_node INTEGER NOT NULL REFERENCES spatial_nodes(id),
    dest_node INTEGER NOT NULL REFERENCES spatial_nodes(id),
    granted_year INTEGER NOT NULL,
    revoked_year INTEGER,
    access TEXT NOT NULL CHECK(access IN ('public_relief','guild','private')),
    PRIMARY KEY(origin_node,dest_node),
    CHECK(origin_node<>dest_node),
    CHECK(revoked_year IS NULL OR revoked_year>=granted_year)
);
CREATE TABLE spatial_node_operations(
    node INTEGER NOT NULL REFERENCES spatial_nodes(id),
    year INTEGER NOT NULL,
    capacity_used INTEGER NOT NULL DEFAULT 0 CHECK(capacity_used>=0),
    upkeep_paid INTEGER NOT NULL DEFAULT 0 CHECK(upkeep_paid>=0),
    field_supported INTEGER NOT NULL CHECK(field_supported IN (0,1)),
    PRIMARY KEY(node,year)
);
CREATE TABLE spatial_transfer_dispositions(
    transfer INTEGER PRIMARY KEY REFERENCES spatial_transfers(id),
    delivered_units INTEGER NOT NULL CHECK(delivered_units>=0),
    lost_units INTEGER NOT NULL CHECK(lost_units>=0),
    loss_reason TEXT NOT NULL CHECK(loss_reason IN ('none','instability','route_denied','capacity','field_failure')),
    CHECK(delivered_units+lost_units>0)
);
"""


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def build_nodes(db, year, seed):
    """Allow wealthy high-qi settlements to construct spatial relay nodes."""
    sites = db.execute(
        '''SELECT
            s.id,
            s.qi,
            e.treasury,
            e.ore,
            e.tools
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=180 AND s.qi>=55 AND e.treasury>=70 AND e.ore>=8 AND e.tools>=4
             AND NOT EXISTS (SELECT 1 FROM spatial_nodes n WHERE n.settlement=s.id)
           ORDER BY s.qi DESC,e.treasury DESC,s.id LIMIT 4'''
    ).fetchall()
    built = 0
    for site, qi, treasury, ore, tools in sites:
        rng = rng_for(seed, 'spatial-build', site, year)
        if rng.randrange(100) >= 20:
            continue
        builder = db.execute(
            '''SELECT
                id,
                realm
            FROM people WHERE home=? AND death IS NULL AND realm>=1
               ORDER BY realm DESC,comprehension DESC,id LIMIT 1''',
            (site,),
        ).fetchone()
        if not builder:
            continue
        bid, realm = builder
        if not db.execute(
            '''UPDATE settlement_economy SET treasury=treasury-45,ore=ore-8,tools=tools-4
               WHERE settlement=? AND treasury>=70 AND ore>=8 AND tools>=4''',
            (site,),
        ).rowcount:
            continue
        tier = max(1, min(4, 1 + realm // 2 + int(qi >= 75)))
        cap = 10 + tier * 8
        upkeep = 4 + tier * 2
        nid = db.execute(
            '''INSERT INTO spatial_nodes
            (settlement,builder,tier,capacity,stability,upkeep_cost,built_year,status)
            VALUES(?,?,?,?,85,?,?,'active')''',
            (site, bid, tier, cap, upkeep, year),
        ).lastrowid
        # A node starts with only a self-administered relief permission.  New
        # links require both constructed endpoints and a recorded grant.
        for (other,) in db.execute('SELECT id FROM spatial_nodes WHERE id<>? ORDER BY id', (nid,)):
            db.execute('''INSERT OR IGNORE INTO spatial_route_permissions
                          (origin_node,dest_node,granted_year,access) VALUES(?,?,?,'public_relief')''',
                       (nid, other, year))
            db.execute('''INSERT OR IGNORE INTO spatial_route_permissions
                          (origin_node,dest_node,granted_year,access) VALUES(?,?,?,'public_relief')''',
                       (other, nid, year))
        detail = f'Constructed tier-{tier} spatial relay node #{nid} at settlement #{site}'
        ev = record(db, year, 'spatial_node_built', bid, detail)
        if _table_exists(db, 'news_notices'):
            from mandate_sim.society import news
            news.add_notice(db, year, site, 'public works', detail,
                            event=ev, witness=bid, lifetime=8)
        built += 1
    return built


def maintain_and_transfer(db, year, seed):
    """Settle annual node upkeep, stability drift, and priority inter-settlement transfers."""
    nodes = db.execute(
        '''SELECT
            n.id,
            n.settlement,
            n.tier,
            n.capacity,
            n.stability,
            n.upkeep_cost,
            n.status,
            s.qi,
            s.food,
            s.shortage,
            e.treasury
        FROM spatial_nodes n JOIN settlements s ON s.id=n.settlement
           JOIN settlement_economy e ON e.settlement=n.settlement
           ORDER BY n.id'''
    ).fetchall()
    active_nodes = []
    for nid, site, tier, cap, stab, upkeep, status, qi, food, shortage, treasury in nodes:
        paid = bool(db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (upkeep, site, upkeep),
        ).rowcount)
        db.execute('''INSERT OR IGNORE INTO spatial_node_operations(node,year,upkeep_paid,field_supported)
                      VALUES(?,?,?,?)''', (nid, year, upkeep if paid else 0, int(qi >= 35)))
        if paid and qi >= 35:
            new_stab = min(100, stab + 3)
        elif paid:
            new_stab = max(0, stab - 2)
        else:
            new_stab = max(0, stab - 10)
        new_status = 'active' if new_stab >= 60 else ('degraded' if new_stab >= 25 else 'offline')
        db.execute(
            'UPDATE spatial_nodes SET stability=?,status=? WHERE id=?',
            (new_stab, new_status, nid),
        )
        if new_status != 'offline':
            active_nodes.append((nid, site, tier, cap, new_stab, food, shortage))

    # Relay emergency food to shortage-hit connected nodes
    if len(active_nodes) < 2:
        return 0
    transfers = 0
    receivers = [n for n in active_nodes if n[6] > 0]
    donors = [n for n in active_nodes if n[6] == 0 and n[5] >= 60]
    for d_nid, d_site, d_tier, d_cap, d_stab, d_food, _ in donors:
        if not receivers:
            break
        r_nid, r_site, r_tier, r_cap, r_stab, _r_food, r_short = receivers[0]
        if r_site == d_site:
            continue
        permission = db.execute('''SELECT 1 FROM spatial_route_permissions
                                   WHERE origin_node=? AND dest_node=? AND granted_year<=?
                                     AND (revoked_year IS NULL OR revoked_year>?)''',
                                (d_nid, r_nid, year, year)).fetchone()
        used_donor = db.execute('SELECT capacity_used FROM spatial_node_operations WHERE node=? AND year=?',
                                (d_nid, year)).fetchone()[0]
        used_receiver = db.execute('SELECT capacity_used FROM spatial_node_operations WHERE node=? AND year=?',
                                   (r_nid, year)).fetchone()[0]
        units = min(d_cap - used_donor, r_cap - used_receiver, r_short, max(0, d_food - 40))
        if units <= 0:
            continue
        if not permission:
            # No cargo leaves custody when a route is denied; the failed
            # transfer itself remains authoritative evidence of the request.
            db.execute('''INSERT INTO spatial_transfers
                (year,origin_node,dest_node,cargo,units,loss_units,fee,status)
                VALUES(?,?,?,'food',?,0,0,'failed')''',
                (year, d_nid, r_nid, units)).lastrowid
            receivers.pop(0)
            continue
        if not db.execute(
            'UPDATE settlements SET food=food-? WHERE id=? AND food>=?',
            (units, d_site, units),
        ).rowcount:
            continue
        rng = rng_for(seed, 'spatial-xfer', d_nid, r_nid, year)
        avg_stab = (d_stab + r_stab) // 2
        if avg_stab >= 70 or rng.randrange(100) < avg_stab:
            loss = max(0, (100 - avg_stab) * units // 400)
            delivered = units - loss
            db.execute('UPDATE settlements SET food=food+? WHERE id=?', (delivered, r_site))
            t_status = 'partial' if loss > 0 else 'delivered'
        else:
            loss = units
            t_status = 'failed'
        fee = max(1, units // 5)
        # Both endpoints pay their actual share only when the relay attempts
        # transport; a receiver without funds cannot receive free capacity.
        if not db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                          (fee, r_site, fee)).rowcount:
            db.execute('UPDATE settlements SET food=food+? WHERE id=?', (units, d_site))
            continue
        db.execute(
            '''INSERT INTO spatial_transfers
            (year,origin_node,dest_node,cargo,units,loss_units,fee,status)
            VALUES(?,?,?,'food',?,?,?,?)''',
            (year, d_nid, r_nid, units, loss, fee, t_status),
        )
        tid = db.execute('SELECT last_insert_rowid()').fetchone()[0]
        db.execute('''INSERT INTO spatial_transfer_dispositions
                      (transfer,delivered_units,lost_units,loss_reason) VALUES(?,?,?,?)''',
                   (tid, units - loss, loss, 'none' if not loss else 'instability'))
        db.execute('''UPDATE spatial_node_operations SET capacity_used=capacity_used+?
                      WHERE node IN (?,?) AND year=?''', (units, d_nid, r_nid, year))
        transfers += 1
        receivers.pop(0)
    return transfers


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'spatial-logistics-enabled'):
        return
    seed = int(world.meta('seed'))
    build_nodes(world.db, year, seed)
    maintain_and_transfer(world.db, year, seed)


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for nid, site, tier, cap, stab, upkeep, status, yr in page_rows(
        db,
        '''SELECT id,settlement,tier,capacity,stability,upkeep_cost,status,built_year
           FROM spatial_nodes ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'Node #{nid} site #{site} [{status}] | T{tier} cap {cap} '
            f'| stability {stab}% | upkeep {upkeep} | built yr {yr}'
        )


def inspect_transfers(db, page=1):
    """Inspect transfers.

    Parameters: db, page.
    """
    for tid, yr, orig, dest, cargo, units, loss, status in page_rows(
        db,
        '''SELECT id,year,origin_node,dest_node,cargo,units,loss_units,status
           FROM spatial_transfers ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'#{tid} yr {yr} node #{orig}->#{dest} | {units} {cargo} '
            f'(loss {loss}) [{status}]'
        )
        disposition = db.execute('''SELECT delivered_units,lost_units,loss_reason
                                    FROM spatial_transfer_dispositions WHERE transfer=?''', (tid,)).fetchone()
        if disposition:
            print(f'  delivered {disposition[0]} | lost {disposition[1]} | {disposition[2]}')


def inspect_routes(db, page=1):
    """Inspect recorded permissions and annual capacity consumption."""
    for origin, dest, granted, revoked, access in page_rows(
            db, '''SELECT origin_node,dest_node,granted_year,revoked_year,access
                    FROM spatial_route_permissions ORDER BY origin_node,dest_node''', (), page):
        print(f'node #{origin}->#{dest} | {access} | granted {granted} | revoked {revoked or "-"}')
    for node, year, used, paid, field in page_rows(
            db, '''SELECT node,year,capacity_used,upkeep_paid,field_supported
                    FROM spatial_node_operations ORDER BY year DESC,node''', (), page):
        print(f'node #{node} | yr {year} | capacity {used} used | upkeep {paid} | field {field}')
