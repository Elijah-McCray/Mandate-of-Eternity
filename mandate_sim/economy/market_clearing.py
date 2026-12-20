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
-- A quote is an offer-side signal; it is deliberately not evidence that a
-- buyer paid that amount.  Appraisals are similarly private opinions.
CREATE TABLE market_quotations(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    material TEXT NOT NULL, quoted_price INTEGER NOT NULL CHECK(quoted_price>=1),
    quoted_supply INTEGER NOT NULL CHECK(quoted_supply>=0),
    source TEXT NOT NULL CHECK(source IN ('market_index','merchant_offer')),
    PRIMARY KEY(settlement,year,material,source)
);
CREATE TABLE market_transactions(
    clearing INTEGER PRIMARY KEY REFERENCES market_clearings(id), year INTEGER NOT NULL,
    material TEXT NOT NULL, buyer_site INTEGER NOT NULL REFERENCES settlements(id),
    seller_site INTEGER NOT NULL REFERENCES settlements(id), quantity INTEGER NOT NULL CHECK(quantity>0),
    transaction_price INTEGER NOT NULL CHECK(transaction_price>=1), total_paid INTEGER NOT NULL CHECK(total_paid>=0)
);
CREATE TABLE market_appraisals(
    id INTEGER PRIMARY KEY, year INTEGER NOT NULL, settlement INTEGER NOT NULL REFERENCES settlements(id),
    material TEXT NOT NULL, appraiser TEXT NOT NULL, private_value INTEGER NOT NULL CHECK(private_value>=1),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100), note TEXT NOT NULL
);
CREATE INDEX market_quote_history ON market_quotations(material,year DESC);
CREATE INDEX market_transaction_history ON market_transactions(material,year DESC);
-- The target is a bounded quote heuristic, rather than a claim that a sale
-- occurred.  It preserves the previous quote so a scarce year cannot create
-- an unbounded price spike.
CREATE TABLE market_price_adjustments(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    material TEXT NOT NULL, previous_price INTEGER NOT NULL CHECK(previous_price>=1),
    target_price INTEGER NOT NULL CHECK(target_price>=1), adjusted_price INTEGER NOT NULL CHECK(adjusted_price>=1),
    unmatched_demand INTEGER NOT NULL CHECK(unmatched_demand>=0),
    unmatched_supply INTEGER NOT NULL CHECK(unmatched_supply>=0),
    PRIMARY KEY(settlement,year,material)
);
CREATE TABLE market_period_statistics(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    material TEXT NOT NULL, supply_qty INTEGER NOT NULL CHECK(supply_qty>=0),
    consumption_qty INTEGER NOT NULL CHECK(consumption_qty>=0),
    trade_volume INTEGER NOT NULL CHECK(trade_volume>=0), median_price INTEGER,
    fixed_basket_index INTEGER NOT NULL CHECK(fixed_basket_index>=1),
    PRIMARY KEY(settlement,year,material)
);
"""

MATERIALS = ('herb', 'timber', 'stone', 'ore', 'paper', 'silk')
BASE_PRICE = {'herb': 6, 'timber': 4, 'stone': 5, 'ore': 7, 'paper': 5, 'silk': 9}
# Population-linked household demand is measured in each material's own lot
# units. Industrial demand is separately evidenced by recorded past use.
RESIDENTS_PER_UNIT={'herb':18,'timber':50,'stone':75,'ore':100,'paper':120,'silk':250}

# Restore the worker's order lifecycle alongside the newer canonical quotes,
# price adjustments and transaction receipts. There is only one quote ledger.
ORDER_SCHEMA = """
CREATE TABLE market_orders(
    id INTEGER PRIMARY KEY, year INTEGER NOT NULL, settlement INTEGER NOT NULL REFERENCES settlements(id),
    material TEXT NOT NULL, side TEXT NOT NULL CHECK(side IN ('buy','sell')),
    quantity INTEGER NOT NULL CHECK(quantity>0),
    filled_qty INTEGER NOT NULL DEFAULT 0 CHECK(filled_qty BETWEEN 0 AND quantity),
    limit_price INTEGER NOT NULL CHECK(limit_price>0), expires_year INTEGER NOT NULL CHECK(expires_year>=year),
    escrow_currency INTEGER NOT NULL DEFAULT 0 CHECK(escrow_currency>=0),
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','partial','filled','expired','cancelled')),
    created_seq INTEGER NOT NULL, delivery_site INTEGER REFERENCES settlements(id)
);
CREATE TABLE market_order_events(
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES market_orders(id), year INTEGER NOT NULL,
    event TEXT NOT NULL CHECK(event IN ('placed','reserved','matched','expired','refunded','rejected')),
    quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity>=0), amount INTEGER NOT NULL DEFAULT 0 CHECK(amount>=0), note TEXT NOT NULL
);
CREATE INDEX market_orders_open ON market_orders(material,side,status,limit_price,created_seq);
CREATE INDEX market_order_events_history ON market_order_events(order_id,year,id);
CREATE TABLE market_order_matches(
    clearing INTEGER PRIMARY KEY REFERENCES market_clearings(id),
    buy_order INTEGER NOT NULL REFERENCES market_orders(id), sell_order INTEGER NOT NULL REFERENCES market_orders(id),
    CHECK(buy_order<>sell_order)
);
"""

SELL_CUSTODY_SCHEMA = """
CREATE TABLE market_sell_lots(
    order_id INTEGER NOT NULL REFERENCES market_orders(id),
    lot INTEGER NOT NULL REFERENCES material_lots(id),
    quantity INTEGER NOT NULL CHECK(quantity>0),
    held_year INTEGER NOT NULL,
    released_year INTEGER,
    disposition TEXT CHECK(disposition IN ('delivered','expired')),
    PRIMARY KEY(order_id,lot), CHECK((released_year IS NULL)=(disposition IS NULL))
);
CREATE UNIQUE INDEX market_sell_lot_active ON market_sell_lots(lot) WHERE released_year IS NULL;
"""

DELIVERY_SCHEMA = """
CREATE TABLE market_delivery_contracts(
    clearing INTEGER PRIMARY KEY REFERENCES market_clearings(id),
    manifest INTEGER NOT NULL UNIQUE REFERENCES freight_manifests(id),
    goods_escrow INTEGER NOT NULL CHECK(goods_escrow>0),
    seller_paid INTEGER NOT NULL DEFAULT 0 CHECK(seller_paid>=0),
    buyer_refund INTEGER NOT NULL DEFAULT 0 CHECK(buyer_refund>=0),
    resolved_year INTEGER,
    CHECK(seller_paid+buyer_refund<=goods_escrow),
    CHECK((resolved_year IS NULL AND seller_paid=0 AND buyer_refund=0)
       OR (resolved_year IS NOT NULL AND seller_paid+buyer_refund=goods_escrow))
);
CREATE INDEX market_delivery_unresolved ON market_delivery_contracts(clearing) WHERE resolved_year IS NULL;
"""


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
        '''SELECT coalesce(sum(remaining_qty),0) FROM available_material_lots
           WHERE current_site=? AND material=? AND status<>'exhausted' ''',
        (settlement, material),
    ).fetchone()
    # Hauling capacity does not create physical material stock.
    return row[0] if row else 0


def _consumption_for(db, settlement, material, year):
    """Read recorded physical consumption; missing provenance simply reports zero."""
    if not _has_table(db, 'material_lot_events'):
        return 0
    row = db.execute('''SELECT coalesce(sum(e.qty),0)
                        FROM material_lot_events e JOIN material_lots l ON l.id=e.lot
                        WHERE e.year=? AND e.kind='consumed' AND e.target_site=? AND l.material=?''',
                     (year, settlement, material)).fetchone()
    return row[0] if row else 0


def _drought_penalty(db, settlement, year, material):
    if material != 'herb' or not _has_table(db, 'drought_logs'):
        return 0
    row = db.execute(
        'SELECT coalesce(max(severity),0) FROM drought_logs WHERE settlement=? AND year=?',
        (settlement, year),
    ).fetchone()
    return (row[0] * 3) if (row and row[0]) else 0


def _ensure_price_schema(db):
    """Make the additive price-evidence ledger available to older worlds."""
    from mandate_sim.runtime.schema_migrations import execute_script
    execute_script(db, '''
    CREATE TABLE IF NOT EXISTS market_quotations(settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL, material TEXT NOT NULL, quoted_price INTEGER NOT NULL CHECK(quoted_price>=1), quoted_supply INTEGER NOT NULL CHECK(quoted_supply>=0), source TEXT NOT NULL CHECK(source IN ('market_index','merchant_offer')), PRIMARY KEY(settlement,year,material,source));
    CREATE TABLE IF NOT EXISTS market_transactions(clearing INTEGER PRIMARY KEY REFERENCES market_clearings(id), year INTEGER NOT NULL, material TEXT NOT NULL, buyer_site INTEGER NOT NULL REFERENCES settlements(id), seller_site INTEGER NOT NULL REFERENCES settlements(id), quantity INTEGER NOT NULL CHECK(quantity>0), transaction_price INTEGER NOT NULL CHECK(transaction_price>=1), total_paid INTEGER NOT NULL CHECK(total_paid>=0));
    CREATE TABLE IF NOT EXISTS market_appraisals(id INTEGER PRIMARY KEY, year INTEGER NOT NULL, settlement INTEGER NOT NULL REFERENCES settlements(id), material TEXT NOT NULL, appraiser TEXT NOT NULL, private_value INTEGER NOT NULL CHECK(private_value>=1), confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100), note TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS market_quote_history ON market_quotations(material,year DESC);
    CREATE INDEX IF NOT EXISTS market_transaction_history ON market_transactions(material,year DESC);
    CREATE TABLE IF NOT EXISTS market_price_adjustments(settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL, material TEXT NOT NULL, previous_price INTEGER NOT NULL CHECK(previous_price>=1), target_price INTEGER NOT NULL CHECK(target_price>=1), adjusted_price INTEGER NOT NULL CHECK(adjusted_price>=1), unmatched_demand INTEGER NOT NULL CHECK(unmatched_demand>=0), unmatched_supply INTEGER NOT NULL CHECK(unmatched_supply>=0), PRIMARY KEY(settlement,year,material));
    CREATE TABLE IF NOT EXISTS market_period_statistics(settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL, material TEXT NOT NULL, supply_qty INTEGER NOT NULL CHECK(supply_qty>=0), consumption_qty INTEGER NOT NULL CHECK(consumption_qty>=0), trade_volume INTEGER NOT NULL CHECK(trade_volume>=0), median_price INTEGER, fixed_basket_index INTEGER NOT NULL CHECK(fixed_basket_index>=1), PRIMARY KEY(settlement,year,material));
    ''')


def _prior_price(db, site, material, base):
    row = db.execute('''SELECT unit_price FROM market_price_indices
                        WHERE settlement=? AND material=? ORDER BY year DESC LIMIT 1''',
                     (site, material)).fetchone()
    return row[0] if row else base


def _adjusted_price(db, site, year, material, supply, demand):
    """Return a smoothed integer quote from stock pressure, with hard bounds."""
    base = BASE_PRICE[material]
    previous = _prior_price(db, site, material, base)
    # target_stock is deliberately demand-relative and never zero.  The ratio
    # approximation avoids float drift while retaining the intended scarcity
    # pressure: target/base stock above one cheapens, below one raises prices.
    target_stock = max(1, demand * 2)
    target = max(1, min(base * 4, (base * target_stock + max(1, supply) - 1) // max(1, supply)))
    adjusted = max(1, min(base * 4, (previous * 2 + target) // 3))
    shortage = max(0, demand - supply)
    excess = max(0, supply - demand)
    db.execute('''INSERT INTO market_price_adjustments
                  (settlement,year,material,previous_price,target_price,adjusted_price,unmatched_demand,unmatched_supply)
                  VALUES(?,?,?,?,?,?,?,?)
                  ON CONFLICT(settlement,year,material) DO UPDATE SET
                  previous_price=excluded.previous_price,target_price=excluded.target_price,
                  adjusted_price=excluded.adjusted_price,unmatched_demand=excluded.unmatched_demand,
                  unmatched_supply=excluded.unmatched_supply''',
               (site, year, material, previous, target, adjusted, shortage, excess))
    return adjusted


def _select_lots(db, seller, material, cap, order=None):
    """Choose whole lots; reserved stock is visible only to its own order."""
    if order is None:
        rows = db.execute('''SELECT id,remaining_qty FROM available_material_lots
            WHERE current_site=? AND material=? AND remaining_qty<=? ORDER BY remaining_qty DESC,id''',
            (seller,material,cap))
    else:
        rows = db.execute('''SELECT l.id,l.remaining_qty FROM market_sell_lots h
            JOIN material_lots l ON l.id=h.lot WHERE h.order_id=? AND h.released_year IS NULL
            AND l.current_site=? AND l.material=? AND l.remaining_qty=h.quantity AND l.remaining_qty<=?
            ORDER BY l.remaining_qty DESC,l.id''', (order,seller,material,cap))
    chosen=[]
    for lot,quantity in rows:
        if quantity<=cap:
            chosen.append((lot,quantity))
            cap-=quantity
            if not cap:
                break
    return chosen


def _order_event(db, order, year, event, quantity=0, amount=0, note=''):
    db.execute('INSERT INTO market_order_events(order_id,year,event,quantity,amount,note) VALUES(?,?,?,?,?,?)',
               (order, year, event, quantity, amount, note))


def _place_order(db, year, site, material, side, qty, limit_price, seq):
    """Bound a buy by actual treasury, retaining funds until fill or expiry."""
    if material not in MATERIALS or side not in ('buy', 'sell') or qty <= 0 or limit_price <= 0:
        return None
    lots = []
    if side == 'sell':
        lots = _select_lots(db,site,material,qty)
        qty = sum(q for _,q in lots)
    else:
        row = db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?', (site,)).fetchone()
        if row is None:
            return None
        already_held = db.execute('SELECT coalesce(sum(escrow_currency),0) FROM market_orders WHERE settlement=? AND status IN (\'open\',\'partial\')', (site,)).fetchone()[0]
        # Keep operating liquidity available for annual municipal services.
        budget = max(0, (row[0]+already_held)//3-already_held)
        qty = min(qty, budget // limit_price)
    if qty <= 0:
        return None
    escrow = qty * limit_price if side == 'buy' else 0
    if escrow and not db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                                 (escrow, site, escrow)).rowcount:
        return None
    order = db.execute('''INSERT INTO market_orders(year,settlement,material,side,quantity,limit_price,expires_year,
                           escrow_currency,created_seq,delivery_site) VALUES(?,?,?,?,?,?,?,?,?,?)''',
                       (year, site, material, side, qty, limit_price, year+1, escrow, seq, site)).lastrowid
    if lots:
        db.executemany('INSERT INTO market_sell_lots(order_id,lot,quantity,held_year) VALUES(?,?,?,?)',
                       ((order,lot,quantity,year) for lot,quantity in lots))
    _order_event(db, order, year, 'placed', qty, escrow, 'Order backed by treasury escrow or exclusive physical lot holds.')
    return order


def _refund_order(db, order, site, year):
    held = db.execute('SELECT escrow_currency FROM market_orders WHERE id=?', (order,)).fetchone()[0]
    if held:
        if not db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (held, site)).rowcount:
            raise ValueError('Market refund has no settlement treasury')
        db.execute('UPDATE market_orders SET escrow_currency=0 WHERE id=?', (order,))
        _order_event(db, order, year, 'refunded', amount=held, note='Unused buyer escrow returned.')


def expire_order(db,order,site,year,reason='Unmatched order expired.'):
    if not db.execute("SELECT 1 FROM market_orders WHERE id=? AND settlement=? AND status IN ('open','partial')",(order,site)).fetchone():
        return False
    _refund_order(db, order, site, year)
    db.execute("UPDATE market_sell_lots SET released_year=?,disposition='expired' WHERE order_id=? AND released_year IS NULL", (year,order))
    db.execute("UPDATE market_orders SET status='expired' WHERE id=?", (order,))
    _order_event(db, order, year, 'expired', note=reason)
    return True


def _expire_orders(db, year):
    for order, site in db.execute('''SELECT id,settlement FROM market_orders
            WHERE status IN ('open','partial') AND expires_year<=? ORDER BY id''', (year,)).fetchall():
        expire_order(db,order,site,year)


def _clear_orders(db, year, material):
    """Match orders to real shipments and move buyer funds into delivery escrow."""
    from mandate_sim.economy import freight_network
    if not rules.get(db,'freight-network-enabled'):
        return
    seed=int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    buys = db.execute("""SELECT id,settlement,limit_price FROM market_orders
        WHERE material=? AND side='buy' AND status IN ('open','partial')
        ORDER BY limit_price DESC,year,created_seq,id""", (material,)).fetchall()
    sells = db.execute("""SELECT id,settlement,limit_price FROM market_orders
        WHERE material=? AND side='sell' AND status IN ('open','partial')
        ORDER BY limit_price,year,created_seq,id""", (material,)).fetchall()
    for bid, buyer, bprice in buys:
        for sid, seller, sprice in sells:
            if bprice < sprice:
                break
            if buyer == seller:
                continue
            want, escrow = db.execute('SELECT quantity-filled_qty,escrow_currency FROM market_orders WHERE id=?', (bid,)).fetchone()
            if want <= 0:
                break
            offer = db.execute('SELECT quantity-filled_qty FROM market_orders WHERE id=?', (sid,)).fetchone()[0]
            price = (bprice+sprice)//2
            cap = min(want, offer, escrow//price)
            if cap <= 0:
                continue
            lots = _select_lots(db,seller,material,cap,sid)
            qty = sum(q for _,q in lots)
            if qty <= 0:
                continue
            tariff = _bridge_tariff(db, seller, buyer)
            db.execute('SAVEPOINT market_match')
            try:
                if tariff and not db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                                             (tariff,buyer,tariff)).rowcount:
                    db.execute('RELEASE market_match')
                    continue
                cost = qty*price
                db.execute('''UPDATE market_orders SET filled_qty=filled_qty+?,escrow_currency=escrow_currency-?,
                              status=CASE WHEN filled_qty+?=quantity THEN 'filled' ELSE 'partial' END WHERE id=?''',
                           (qty,cost,qty,bid))
                db.execute('''UPDATE market_orders SET filled_qty=filled_qty+?,
                              status=CASE WHEN filled_qty+?=quantity THEN 'filled' ELSE 'partial' END WHERE id=?''', (qty,qty,sid))
                if tariff:
                    owner = min(seller,buyer)
                    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (tariff,owner))
                    db.execute('UPDATE toll_bridges SET revenue_total=revenue_total+? WHERE first_site=? AND second_site=?',
                               (tariff,owner,max(seller,buyer)))
                for index,(lot,lot_qty) in enumerate(lots):
                    lot_tariff=tariff if index==0 else 0
                    clearing = db.execute('''INSERT INTO market_clearings(year,material,seller_site,buyer_site,quantity,unit_price,tariff)
                                              VALUES(?,?,?,?,?,?,?)''', (year,material,seller,buyer,lot_qty,price,lot_tariff)).lastrowid
                    db.execute('INSERT INTO market_order_matches VALUES(?,?,?)', (clearing,bid,sid))
                    manifest=freight_network.dispatch_market_lot(db,year,seed,clearing,sid,lot,seller,buyer,material,lot_qty,lot_tariff)
                    db.execute('INSERT INTO market_delivery_contracts(clearing,manifest,goods_escrow) VALUES(?,?,?)',
                               (clearing,manifest,lot_qty*price))
                    _order_event(db,bid,year,'matched',lot_qty,lot_qty*price,f'Clearing #{clearing} committed to freight #{manifest}; payment held pending delivery.')
                    _order_event(db,sid,year,'matched',lot_qty,0,f'Clearing #{clearing} handed to freight #{manifest}; seller paid for actual arrival.')
                if qty == want:
                    _refund_order(db,bid,buyer,year)
                db.execute('RELEASE market_match')
            except Exception:
                db.execute('ROLLBACK TO market_match')
                db.execute('RELEASE market_match')
                raise


def settle_delivery_contracts(db,year):
    """Pay for delivered units once and refund the buyer for transit losses.

    Route tolls are paid at dispatch, so remain a real sunk transport charge
    even when the cargo is lost. No payment or transaction is invented for
    undelivered goods. Legacy immediate clearings remain unchanged.
    """
    rows=db.execute('''SELECT d.clearing,d.goods_escrow,c.material,c.seller_site,c.buyer_site,c.quantity,
        c.unit_price,c.tariff,m.delivered_qty,m.spoiled_qty,m.resolved_year,o.buy_order,o.sell_order
        FROM market_delivery_contracts d JOIN market_clearings c ON c.id=d.clearing
        JOIN freight_manifests m ON m.id=d.manifest JOIN market_order_matches o ON o.clearing=d.clearing
        WHERE d.resolved_year IS NULL AND m.status IN ('delivered','partial_loss','lost') AND m.resolved_year<=?
        ORDER BY m.resolved_year,d.clearing''',(year,)).fetchall()
    for clearing,held,material,seller,buyer,qty,price,tariff,delivered,lost,resolved,bid,sid in rows:
        if delivered+lost!=qty or held!=qty*price:
            raise ValueError('Market delivery manifest does not reconcile with contracted stock and escrow')
        paid=delivered*price
        refund=held-paid
        db.execute('SAVEPOINT market_delivery')
        try:
            if paid and not db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',(paid,seller)).rowcount:
                raise ValueError('Market delivery seller treasury missing')
            if refund and not db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',(refund,buyer)).rowcount:
                raise ValueError('Market delivery buyer treasury missing')
            if delivered:
                db.execute('INSERT INTO market_transactions VALUES(?,?,?,?,?,?,?,?)',
                           (clearing,resolved,material,buyer,seller,delivered,price,paid+tariff))
            if refund:
                _order_event(db,bid,resolved,'refunded',lost,refund,f'Clearing #{clearing} transit loss refunded; dispatch toll not refunded.')
            if not db.execute('''UPDATE market_delivery_contracts SET seller_paid=?,buyer_refund=?,resolved_year=?
                WHERE clearing=? AND resolved_year IS NULL''',(paid,refund,resolved,clearing)).rowcount:
                raise ValueError('Market delivery contract already settled')
        except BaseException:
            db.execute('ROLLBACK TO market_delivery')
            raise
        finally:
            db.execute('RELEASE market_delivery')


def step_markets(db, year):
    """Compute commodity price indices and clear bilateral surplus->deficit trades."""
    _ensure_price_schema(db)
    _expire_orders(db, year)
    sites = db.execute(
        'SELECT id,population FROM settlements ORDER BY id'
    ).fetchall()
    inbound={(site,material):qty for site,material,qty in db.execute('''SELECT dest_site,cargo_kind,sum(quantity-spoiled_qty)
        FROM freight_manifests WHERE status IN ('in_transit','delayed') GROUP BY dest_site,cargo_kind''')}
    previous_use={(site,material):qty for site,material,qty in db.execute('''SELECT e.target_site,l.material,sum(e.qty)
        FROM material_lot_events e JOIN material_lots l ON l.id=e.lot WHERE e.kind='consumed' AND e.year=?
        GROUP BY e.target_site,l.material''',(year-1,))}
    for material in MATERIALS:
        surpluses = []
        deficits = []
        for site, pop in sites:
            supply = _supply_for(db, site, material)
            demand = (max(4,pop//RESIDENTS_PER_UNIT[material]) if pop else 0)+previous_use.get((site,material),0)+_drought_penalty(db,site,year,material)
            price = _adjusted_price(db, site, year, material, supply, demand)
            if supply >= demand + 8:
                state = 'surplus'
                surpluses.append((site, supply - demand, price))
            elif supply + 4 < demand:
                state = 'scarce'
                # An incoming physical lot is not local availability, but
                # avoids repeatedly ordering the same expected delivery.
                pending=max(0,demand-supply-inbound.get((site,material),0))
                if pending:
                    deficits.append((site,pending,price))
            else:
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
            db.execute('''INSERT INTO market_quotations
                          (settlement,year,material,quoted_price,quoted_supply,source)
                          VALUES(?,?,?,?,?,'market_index')
                          ON CONFLICT(settlement,year,material,source) DO UPDATE SET
                          quoted_price=excluded.quoted_price,quoted_supply=excluded.quoted_supply''',
                       (site, year, material, price, supply))
            # A local valuation may differ from the posted quotation; it never
            # changes cash balances and therefore cannot fabricate a sale.
            private_value = max(1, price + (2 if state == 'scarce' else -1 if state == 'surplus' else 0))
            db.execute('''INSERT INTO market_appraisals
                          (year,settlement,material,appraiser,private_value,confidence,note)
                          VALUES(?,?,?,?,?,?,?)''',
                       (year, site, material, 'settlement steward', private_value,
                        55 if state == 'balanced' else 42, 'Local stock-and-demand appraisal.'))

        # Both offers and requests remain visible even when the market cannot
        # find a counterparty. Only real matched stock creates a transaction.
        for seq, (site, quantity, price) in enumerate(surpluses):
            _place_order(db, year, site, material, 'sell', quantity, price, seq)
        for seq, (site, quantity, price) in enumerate(deficits):
            _place_order(db, year, site, material, 'buy', quantity, price, seq)
        _clear_orders(db, year, material)


def finalize_period_statistics(db,year):
    """Snapshot complete annual flows once, after all producers/consumers.

    Quote-time stock remains in market_price_indices; this table measures
    end-of-period availability and actual paid deliveries. Aggregate scans
    replace repeated inventory and event queries per settlement/material.
    """
    from collections import defaultdict
    supply={(site,mat):qty for site,mat,qty in db.execute('''SELECT current_site,material,sum(remaining_qty)
        FROM available_material_lots GROUP BY current_site,material''')}
    consumption={(site,mat):qty for site,mat,qty in db.execute('''SELECT e.target_site,l.material,sum(e.qty)
        FROM material_lot_events e JOIN material_lots l ON l.id=e.lot WHERE e.year=? AND e.kind='consumed'
        GROUP BY e.target_site,l.material''',(year,))}
    volumes=defaultdict(int); prices=defaultdict(list)
    for buyer,seller,mat,qty,price in db.execute('''SELECT buyer_site,seller_site,material,quantity,transaction_price
        FROM market_transactions WHERE year=? ORDER BY transaction_price,clearing''',(year,)):
        for site in (buyer,seller):
            volumes[(site,mat)]+=qty
            prices[(site,mat)].append(price)
    rows=[]
    for site,mat,quote in db.execute('SELECT settlement,material,adjusted_price FROM market_price_adjustments WHERE year=?',(year,)):
        key=(site,mat); observations=prices[key]
        rows.append((site,year,mat,supply.get(key,0),consumption.get(key,0),volumes[key],
                     observations[len(observations)//2] if observations else None,max(1,quote*100//BASE_PRICE[mat])))
    db.executemany('''INSERT INTO market_period_statistics(settlement,year,material,supply_qty,consumption_qty,trade_volume,median_price,fixed_basket_index)
        VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(settlement,year,material) DO UPDATE SET supply_qty=excluded.supply_qty,
        consumption_qty=excluded.consumption_qty,trade_volume=excluded.trade_volume,median_price=excluded.median_price,
        fixed_basket_index=excluded.fixed_basket_index''', rows)


def step(world, year):
    if not rules.get(world.db, 'market-clearing-enabled'):
        _expire_orders(world.db,year)
        return
    step_markets(world.db, year)


def inspect_orders(db, page=1):
    """Show the outstanding and settled order ledger, not theoretical prices."""
    for order, year, site, material, side, quantity, filled, price, escrow, status in page_rows(
            db, '''SELECT id,year,settlement,material,side,quantity,filled_qty,limit_price,escrow_currency,status
                   FROM market_orders ORDER BY year DESC,id DESC''', (), page):
        print(f'Order #{order} | yr {year} site #{site} | {side} {material} committed {filled}/{quantity} at limit {price} | uncommitted escrow {escrow} | {status}')


def inspect(db, page=1):
    print('Executed transactions (paid prices):')
    for cid, yr, mat, seller, buyer, qty, price, tariff in page_rows(
        db,
        '''SELECT t.clearing,t.year,t.material,t.seller_site,t.buyer_site,t.quantity,t.transaction_price,c.tariff
           FROM market_transactions t JOIN market_clearings c ON c.id=t.clearing ORDER BY t.year DESC,t.clearing DESC''',
        (),
        page,
    ):
        print(
            f'Trade #{cid} yr {yr} {mat} | #{seller}->#{buyer} '
            f'| qty {qty} @ {price} (tariff {tariff})'
        )
    print('Pending physical deliveries:')
    for clearing,manifest,dest,qty,held,eta in page_rows(db,'''SELECT d.clearing,d.manifest,m.dest_site,m.quantity-m.spoiled_qty,d.goods_escrow,m.eta_year
        FROM market_delivery_contracts d JOIN freight_manifests m ON m.id=d.manifest WHERE d.resolved_year IS NULL
        ORDER BY m.eta_year,d.clearing''',(),page):
        print(f'Clearing #{clearing} freight #{manifest} -> site #{dest}: {qty} remaining, escrow {held}, ETA {eta}')
    if _has_table(db, 'market_quotations'):
        print('Recent quotations (not completed sales):')
        for site, yr, material, price, supply in page_rows(
            db, '''SELECT settlement,year,material,quoted_price,quoted_supply
                   FROM market_quotations WHERE source='market_index'
                   ORDER BY year DESC,settlement,material''', (), page
        ):
            print(f'Quote yr {yr} site #{site} {material}: {price}/unit (reported supply {supply})')
    if _has_table(db, 'market_appraisals'):
        print('Recent private appraisals (non-binding):')
        for yr, site, material, value, confidence in page_rows(
            db, '''SELECT year,settlement,material,private_value,confidence FROM market_appraisals
                   ORDER BY id DESC''', (), page
        ):
            print(f'Appraisal yr {yr} site #{site} {material}: {value}/unit ({confidence}% confidence)')
    if _has_table(db, 'market_price_adjustments'):
        print('Bounded price adjustments (quotes, not sales):')
        for site, yr, material, previous, target, adjusted, shortage, excess in page_rows(
            db, '''SELECT settlement,year,material,previous_price,target_price,adjusted_price,
                          unmatched_demand,unmatched_supply
                   FROM market_price_adjustments ORDER BY year DESC,settlement,material''', (), page
        ):
            print(f'Price yr {yr} site #{site} {material}: {previous}->{adjusted} '
                  f'(target {target}; unmet demand {shortage}, surplus {excess})')
    if _has_table(db, 'market_period_statistics'):
        print('Market flow statistics (not a welfare measure):')
        for site, yr, material, supply, consumed, volume, median, index in page_rows(
            db, '''SELECT settlement,year,material,supply_qty,consumption_qty,trade_volume,
                          median_price,fixed_basket_index
                   FROM market_period_statistics ORDER BY year DESC,settlement,material''', (), page
        ):
            print(f'Stats yr {yr} site #{site} {material}: stock {supply}, consumed {consumed}, '
                  f'trade {volume}, median {median or "-"}, index {index}')
