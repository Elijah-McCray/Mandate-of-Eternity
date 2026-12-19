"""Inter-settlement market clearing, freight tariffs, and price-index ledger.

Implements Section 027 of the Mandate of Eternity specification:
- Computes annual settlement-level commodity prices (`herb`, `timber`, `stone`,
  `ore`, `paper`, `silk`) from live `material_lots` supply vs population demand.
- Matches surplus and deficit settlements into cleared trade shipments, factoring
  crossing tolls from `toll_bridges` where present.
- Records durable price indices and clearing receipts without inflating wealth.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE market_price_indices(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    material TEXT NOT NULL CHECK(material IN ('herb','timber','stone','ore','paper','silk')),
    supply_qty INTEGER NOT NULL CHECK(supply_qty>=0),
    demand_qty INTEGER NOT NULL CHECK(demand_qty>=0),
    unit_price INTEGER NOT NULL CHECK(unit_price>=1),
    state TEXT NOT NULL CHECK(state IN ('surplus','balanced','scarce')),
    PRIMARY KEY(settlement,year,material)
);
CREATE TABLE market_clearings(
    id INTEGER PRIMARY KEY,
    year INTEGER NOT NULL,
    material TEXT NOT NULL,
    seller_site INTEGER NOT NULL REFERENCES settlements(id),
    buyer_site INTEGER NOT NULL REFERENCES settlements(id),
    quantity INTEGER NOT NULL CHECK(quantity>0),
    unit_price INTEGER NOT NULL CHECK(unit_price>=1),
    tariff INTEGER NOT NULL DEFAULT 0 CHECK(tariff>=0),
    CHECK(seller_site<>buyer_site)
);
CREATE INDEX market_idx_by_year ON market_price_indices(year DESC,material,state);
CREATE INDEX market_clear_by_year ON market_clearings(year DESC,id DESC);
"""

MATERIALS = ('herb', 'timber', 'stone', 'ore', 'paper', 'silk')
BASE_PRICE = {'herb': 6, 'timber': 4, 'stone': 5, 'ore': 7, 'paper': 5, 'silk': 9}


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _bridge_tariff(db, a, b):
    if not _has_table(db, 'toll_bridges'):
        return 0
    lo, hi = (a, b) if a < b else (b, a)
    row = db.execute(
        "SELECT toll_rate FROM toll_bridges WHERE first_site=? AND second_site=? AND status='open'",
        (lo, hi),
    ).fetchone()
    return row[0] if row else 0


def _supply_for(db, settlement, material):
    if not _has_table(db, 'material_lots'):
        return 0
    row = db.execute(
        '''SELECT coalesce(sum(remaining_qty),0) FROM material_lots
           WHERE current_site=? AND material=? AND status<>'exhausted' ''',
        (settlement, material),
    ).fetchone()
    raw_supply = row[0] if row else 0
    if _has_table(db, 'husbandry_assignments'):
        hrow = db.execute(
            "SELECT count(*) FROM husbandry_assignments WHERE settlement=? AND duty IN ('hauling','courier') AND status='active'",
            (settlement,),
        ).fetchone()
        if hrow and hrow[0] > 0:
            raw_supply += min(6, hrow[0] * 2)
    return raw_supply


def _drought_penalty(db, settlement, year, material):
    if material != 'herb' or not _has_table(db, 'drought_logs'):
        return 0
    row = db.execute(
        'SELECT coalesce(max(severity),0) FROM drought_logs WHERE settlement=? AND year=?',
        (settlement, year),
    ).fetchone()
    return (row[0] * 3) if (row and row[0]) else 0


def step_markets(db, year):
    """Compute commodity price indices and clear bilateral surplus->deficit trades."""
    sites = db.execute(
        'SELECT id,population FROM settlements ORDER BY id LIMIT 14'
    ).fetchall()
    for material in MATERIALS:
        surpluses = []
        deficits = []
        for site, pop in sites:
            raw_supply = _supply_for(db, site, material)
            supply = max(0, raw_supply - _drought_penalty(db, site, year, material))
            demand = max(4, min(40, pop // 18))
            base = BASE_PRICE[material]
            if supply >= demand + 8:
                price = max(1, base - 2)
                state = 'surplus'
                surpluses.append((site, supply - demand, price))
            elif supply + 4 < demand:
                price = base + 3
                state = 'scarce'
                deficits.append((site, demand - supply, price))
            else:
                price = base
                state = 'balanced'
            db.execute(
                '''INSERT INTO market_price_indices
                   (settlement,year,material,supply_qty,demand_qty,unit_price,state)
                   VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(settlement,year,material) DO UPDATE SET
                     supply_qty=excluded.supply_qty,
                     demand_qty=excluded.demand_qty,
                     unit_price=excluded.unit_price,
                     state=excluded.state''',
                (site, year, material, supply, demand, price, state),
            )

        if surpluses and deficits:
            seller, s_qty, s_price = surpluses[0]
            buyer, d_qty, d_price = deficits[0]
            if seller != buyer:
                qty = min(s_qty, d_qty, 12)
                clear_price = max(1, (s_price + d_price) // 2)
                tariff = _bridge_tariff(db, seller, buyer)
                total_cost = max(1, (qty * clear_price) // 4) + tariff
                paid = db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                    (total_cost, buyer, total_cost),
                ).rowcount
                if not paid:
                    continue
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                    (total_cost - tariff, seller),
                )
                if _has_table(db, 'material_lots'):
                    lot_row = db.execute(
                        '''SELECT id,remaining_qty FROM material_lots
                           WHERE current_site=? AND material=? AND remaining_qty>=?
                           ORDER BY id LIMIT 1''',
                        (seller, material, qty),
                    ).fetchone()
                    if lot_row:
                        db.execute(
                            'UPDATE material_lots SET current_site=? WHERE id=?',
                            (buyer, lot_row[0]),
                        )
                        db.execute(
                            '''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                               VALUES(?,?,'transferred',?,?,?)''',
                            (lot_row[0], year, lot_row[1], buyer,
                             f'Market clearing from #{seller} to #{buyer}.'),
                        )
                db.execute(
                    '''INSERT INTO market_clearings
                       (year,material,seller_site,buyer_site,quantity,unit_price,tariff)
                       VALUES(?,?,?,?,?,?,?)''',
                    (year, material, seller, buyer, qty, clear_price, tariff),
                )


def step(world, year):
    if not rules.get(world.db, 'market-clearing-enabled'):
        return
    step_markets(world.db, year)


def inspect(db, page=1):
    for cid, yr, mat, seller, buyer, qty, price, tariff in page_rows(
        db,
        '''SELECT id,year,material,seller_site,buyer_site,quantity,unit_price,tariff
           FROM market_clearings ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Trade #{cid} yr {yr} {mat} | #{seller}->#{buyer} '
            f'| qty {qty} @ {price} (tariff {tariff})'
        )
