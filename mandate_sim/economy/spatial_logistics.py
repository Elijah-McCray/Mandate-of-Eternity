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
        units = min(d_cap, r_cap, r_short, max(0, d_food - 40))
        if units <= 0:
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
        db.execute(
            '''INSERT INTO spatial_transfers
            (year,origin_node,dest_node,cargo,units,loss_units,fee,status)
            VALUES(?,?,?,'food',?,?,?,?)''',
            (year, d_nid, r_nid, units, loss, fee, t_status),
        )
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
