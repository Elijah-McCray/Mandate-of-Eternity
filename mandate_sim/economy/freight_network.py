"""Multi-hop freight manifests, carrier custody, and transit-hazard settlement.

Implements Sections 027, 052, 077, and 106 of the Mandate of Eternity specification:
- Tracks cargo manifests separately from title ownership (`material_lots`) so
  carriers hold bounded custody during transit without duplicating goods.
- Computes route delays and spoilage risk from live `roads`, `drought_logs`,
  `river_flood_events`, `toll_bridges`, and active `husbandry_assignments`.
- Settles arrivals, partial spoilage, and losses atomically with SHA-256
  manifest digests and immutable transit event logs.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE freight_manifests(
    id INTEGER PRIMARY KEY,
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    dest_site INTEGER NOT NULL REFERENCES settlements(id),
    material_lot INTEGER REFERENCES material_lots(id),
    cargo_kind TEXT NOT NULL CHECK(cargo_kind IN ('herb','timber','stone','ore','paper','silk','grain')),
    quantity INTEGER NOT NULL CHECK(quantity>0),
    delivered_qty INTEGER NOT NULL DEFAULT 0 CHECK(delivered_qty>=0),
    spoiled_qty INTEGER NOT NULL DEFAULT 0 CHECK(spoiled_qty>=0),
    dispatched_year INTEGER NOT NULL,
    eta_year INTEGER NOT NULL,
    resolved_year INTEGER,
    toll_paid INTEGER NOT NULL DEFAULT 0 CHECK(toll_paid>=0),
    delay_penalty INTEGER NOT NULL DEFAULT 0 CHECK(delay_penalty>=0),
    carrier_kind TEXT NOT NULL CHECK(carrier_kind IN ('cart','barge','beast_team','courier')),
    manifest_digest TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK(status IN ('in_transit','delayed','delivered','partial_loss','lost')),
    CHECK(origin_site<>dest_site),
    CHECK(delivered_qty+spoiled_qty<=quantity)
);
CREATE TABLE freight_transit_events(
    id INTEGER PRIMARY KEY,
    manifest INTEGER NOT NULL REFERENCES freight_manifests(id),
    year INTEGER NOT NULL,
    event_code TEXT NOT NULL CHECK(event_code IN (
        'DISPATCHED','TOLL_CLEARED','WEATHER_DELAY','SPOILAGE_NOTED','DELIVERED','CARGO_LOST'
    )),
    detail TEXT NOT NULL
);
CREATE INDEX freight_by_status ON freight_manifests(status,eta_year,id);
CREATE INDEX freight_by_dest ON freight_manifests(dest_site,dispatched_year DESC);
CREATE INDEX freight_ev_by_man ON freight_transit_events(manifest,year DESC,id DESC);
-- A material lot remains owned by its source while a carrier has custody, but
-- it is unavailable to ordinary production until the manifest settles.  This
-- avoids representing a wagon load as a second, duplicated stock balance.
CREATE TABLE freight_lot_holds(
    manifest INTEGER PRIMARY KEY REFERENCES freight_manifests(id),
    lot INTEGER NOT NULL REFERENCES material_lots(id),
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    held_qty INTEGER NOT NULL CHECK(held_qty>0),
    held_year INTEGER NOT NULL,
    released_year INTEGER,
    disposition TEXT CHECK(disposition IN ('delivered','lost','returned')),
    CHECK((released_year IS NULL)=(disposition IS NULL))
);
CREATE UNIQUE INDEX freight_holds_open ON freight_lot_holds(lot) WHERE released_year IS NULL;
"""

CARGO_KINDS = ('herb', 'timber', 'stone', 'ore', 'paper', 'silk', 'grain')
CARRIERS = ('cart', 'barge', 'beast_team', 'courier')

HOLD_MIGRATION_SCHEMA = """
CREATE TABLE IF NOT EXISTS freight_lot_holds(
    manifest INTEGER PRIMARY KEY REFERENCES freight_manifests(id),
    lot INTEGER NOT NULL REFERENCES material_lots(id),
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    held_qty INTEGER NOT NULL CHECK(held_qty>0), held_year INTEGER NOT NULL,
    released_year INTEGER, disposition TEXT CHECK(disposition IN ('delivered','lost','returned')),
    CHECK((released_year IS NULL)=(disposition IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS freight_holds_open ON freight_lot_holds(lot) WHERE released_year IS NULL;
"""


def upgrade_holds(db):
    """Preserve transit history while allowing a delivered lot to travel again."""
    from mandate_sim.runtime.schema_migrations import statements
    indexes = db.execute("PRAGMA index_list('freight_lot_holds')").fetchall()
    if any(row[2] and not row[4] and row[3] == 'u' for row in indexes):
        schema = next(statements(HOLD_MIGRATION_SCHEMA)).replace('IF NOT EXISTS freight_lot_holds', 'freight_lot_holds_rebuild', 1)
        db.execute(schema)
        db.execute('INSERT INTO freight_lot_holds_rebuild SELECT * FROM freight_lot_holds')
        db.execute('DROP TABLE freight_lot_holds')
        db.execute('ALTER TABLE freight_lot_holds_rebuild RENAME TO freight_lot_holds')
    # An older nonunique partial index can safely be strengthened as well.
    db.execute('DROP INDEX IF EXISTS freight_holds_open')
    db.execute('CREATE UNIQUE INDEX freight_holds_open ON freight_lot_holds(lot) WHERE released_year IS NULL')


@dataclass(frozen=True)
class TransitAssessment:
    """Computed delay and spoilage outcome for an in-transit manifest."""
    delay_years: int
    spoil_qty: int
    lost: bool
    note: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _manifest_digest(origin, dest, cargo, qty, year, carrier, lot=None, clearing=None):
    payload = {
        'origin': origin,
        'dest': dest,
        'cargo': cargo,
        'qty': qty,
        'year': year,
        'carrier': carrier,
        'lot': lot,
        'market_clearing': clearing,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def _toll_rate(db, a, b):
    if not _has_table(db, 'toll_bridges'):
        return 0
    lo, hi = (a, b) if a < b else (b, a)
    row = db.execute(
        "SELECT toll_rate FROM toll_bridges WHERE first_site=? AND second_site=? AND status='open'",
        (lo, hi),
    ).fetchone()
    return row[0] if row else 0


def _pick_carrier(db, origin, rng):
    if _has_table(db, 'husbandry_assignments'):
        row = db.execute(
            "SELECT 1 FROM husbandry_assignments WHERE settlement=? AND duty='hauling' AND status='active' LIMIT 1",
            (origin,),
        ).fetchone()
        if row:
            return 'beast_team'
    if _has_table(db, 'river_barges'):
        row = db.execute(
            "SELECT 1 FROM river_barges WHERE settlement=? AND status='active' LIMIT 1",
            (origin,),
        ).fetchone()
        if row:
            return 'barge'
    return CARRIERS[rng.randrange(len(CARRIERS))]


def dispatch_market_lot(db,year,seed,clearing,order,lot,origin,dest,cargo,qty,toll):
    """Transfer a matched sell-order hold to the carrier, not the destination.

    The market is responsible for payment escrow and toll settlement. The
    exact same freight risk, custody and arrival ledger is used for both
    commercial orders and ordinary freight.
    """
    held=db.execute('''SELECT 1 FROM market_sell_lots h JOIN material_lots l ON l.id=h.lot
        WHERE h.order_id=? AND h.lot=? AND h.released_year IS NULL AND h.quantity=?
        AND l.remaining_qty=? AND l.current_site=? AND l.material=?
        AND NOT EXISTS(SELECT 1 FROM freight_lot_holds f WHERE f.lot=l.id AND f.released_year IS NULL)
        AND NOT EXISTS(SELECT 1 FROM auction_material_custody a WHERE a.material_lot=l.id AND a.released_year IS NULL)
        AND NOT EXISTS(SELECT 1 FROM auction_escrow_lots a WHERE a.item_kind='material_lot' AND a.item_ref=l.id AND a.status='open')''',
        (order,lot,qty,qty,origin,cargo)).fetchone()
    if not held:
        raise ValueError('Market shipment no longer holds the exact physical lot')
    rng=rng_for(seed,'market-freight-dispatch',clearing,lot,year)
    carrier=_pick_carrier(db,origin,rng)
    eta=year+1+int(carrier=='cart' and rng.randrange(100)<25)
    digest=_manifest_digest(origin,dest,cargo,qty,year,carrier,lot,clearing)
    manifest=db.execute('''INSERT INTO freight_manifests(origin_site,dest_site,material_lot,cargo_kind,quantity,
        dispatched_year,eta_year,toll_paid,carrier_kind,manifest_digest,status)
        VALUES(?,?,?,?,?,?,?,?,?,?,'in_transit')''',(origin,dest,lot,cargo,qty,year,eta,toll,carrier,digest)).lastrowid
    # The legacy hold disposition 'delivered' means relinquished by the sell
    # order; the separate manifest now records actual arrival and losses.
    db.execute("UPDATE market_sell_lots SET released_year=?,disposition='delivered' WHERE order_id=? AND lot=? AND released_year IS NULL",
               (year,order,lot))
    db.execute('INSERT INTO freight_lot_holds(manifest,lot,origin_site,held_qty,held_year) VALUES(?,?,?,?,?)',
               (manifest,lot,origin,qty,year))
    db.execute("INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note) VALUES(?,?,'transferred',?,?,?)",
               (lot,year,qty,origin,f'Market clearing #{clearing} handed to carrier manifest #{manifest}; destination #{dest}.'))
    db.execute("INSERT INTO freight_transit_events(manifest,year,event_code,detail) VALUES(?,?,'DISPATCHED',?)",
               (manifest,year,f'Commercial clearing #{clearing}: {qty} {cargo} for site #{dest}.'))
    if toll:
        db.execute("INSERT INTO freight_transit_events(manifest,year,event_code,detail) VALUES(?,?,'TOLL_CLEARED',?)",
                   (manifest,year,f'Commercial clearing #{clearing} paid route toll {toll}.'))
    from mandate_sim.economy import spatial_freight
    spatial_freight.assign_manifest(db,manifest,origin,dest,qty,year)
    return manifest


def _assess_transit(db, origin, dest, cargo, qty, carrier, year, rng):
    delay = 0
    notes = []
    lo,hi=sorted((origin,dest))
    if _has_table(db,'toll_bridges'):
        bridge=db.execute('SELECT status FROM toll_bridges WHERE first_site=? AND second_site=?',(lo,hi)).fetchone()
        if bridge and bridge[0] in ('restricted','closed'):
            delay+=1
            notes.append('restricted crossing')
    if _has_table(db,'trade_routes'):
        route=db.execute('''SELECT max(condition_pct) FROM trade_routes WHERE
            (origin_site=? AND dest_site=?) OR (origin_site=? AND dest_site=?)''',(origin,dest,dest,origin)).fetchone()[0]
        if route is not None and route<35:
            delay+=1
            notes.append('poor route condition')
    if _has_table(db, 'river_flood_events'):
        row = db.execute(
            '''SELECT max(crest_level) FROM river_flood_events
               WHERE settlement IN (?,?) AND year=? AND outcome IN ('overtopped','breached')''',
            (origin, dest, year),
        ).fetchone()
        if row and row[0] is not None:
            delay += 1
            notes.append(f'flood crest {row[0]}/5')
    if _has_table(db, 'drought_logs') and cargo in ('herb', 'grain'):
        row = db.execute(
            '''SELECT max(severity) FROM drought_logs
               WHERE settlement IN (?,?) AND year=?''',
            (origin, dest, year),
        ).fetchone()
        if row and row[0] is not None and row[0] >= 3:
            delay += 1
            notes.append(f'drought severity {row[0]}/5')

    if carrier == 'beast_team' and delay > 0:
        delay = max(0, delay - 1)
        notes.append('beast team offset')

    perishable = cargo in ('herb', 'grain', 'paper', 'silk')
    spoil_pct = (6 if perishable else 1) + delay * 5
    spoil_qty = 0
    if rng.randrange(100) < spoil_pct * 3:
        spoil_qty = min(qty,max(1,(qty*spoil_pct)//100)) if qty>0 and (qty>1 or perishable) else 0
    lost = (delay >= 2 and rng.randrange(100) < 12)
    note = '; '.join(notes) if notes else 'clear route'
    return TransitAssessment(delay_years=delay, spoil_qty=spoil_qty, lost=lost, note=note)


def _dispatch_new_manifests(db, year, seed):
    """Create bounded freight manifests between active settlements."""
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id').fetchall()]
    if len(sites) < 2:
        return
    for index,origin in enumerate(sites):
        rng = rng_for(seed, 'freight-dispatch', origin, year)
        if rng.randrange(100) >= 28:
            continue
        dest = sites[(index + 1 + rng.randrange(len(sites) - 1)) % len(sites)]
        lot_id = None
        cargo = CARGO_KINDS[rng.randrange(len(CARGO_KINDS))]
        qty = 4 + rng.randrange(10)
        if _has_table(db, 'material_lots'):
            row = db.execute(
                '''SELECT id,material,remaining_qty FROM available_material_lots
                   WHERE current_site=? AND remaining_qty>0
                     AND NOT EXISTS(SELECT 1 FROM freight_lot_holds h
                                    WHERE h.lot=available_material_lots.id AND h.released_year IS NULL)
                   ORDER BY remaining_qty DESC,id LIMIT 1''',
                (origin,),
            ).fetchone()
            if row:
                lot_id, cargo, avail = row
                # Material lots are indivisible custody records.  A manifest
                # carries one whole lot, preserving a single physical chain.
                qty = avail
            else:
                # Do not create an unbacked material manifest on worlds that
                # already use provenance.  Legacy worlds without that schema
                # retain the abstract freight path.
                continue
        carrier = _pick_carrier(db, origin, rng)
        toll = _toll_rate(db, origin, dest)
        if toll > 0:
            paid = db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                (toll, origin, toll),
            ).rowcount
            if not paid:
                continue
        eta = year + 1 + (1 if carrier == 'cart' and rng.randrange(100) < 25 else 0)
        digest = _manifest_digest(origin, dest, cargo, qty, year, carrier,lot_id)
        cur = db.execute(
            '''INSERT OR IGNORE INTO freight_manifests
               (origin_site,dest_site,material_lot,cargo_kind,quantity,
                dispatched_year,eta_year,toll_paid,carrier_kind,manifest_digest,status)
               VALUES(?,?,?,?,?,?,?,?,?,?,'in_transit')''',
            (origin, dest, lot_id, cargo, qty, year, eta, toll, carrier, digest),
        )
        if cur.rowcount:
            mid = cur.lastrowid
            if lot_id is not None:
                db.execute(
                    '''INSERT INTO freight_lot_holds(manifest,lot,origin_site,held_qty,held_year)
                       VALUES(?,?,?,?,?)''',
                    (mid, lot_id, origin, qty, year),
                )
                db.execute(
                    '''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                       VALUES(?,?,'transferred',?,?,?)''',
                    (lot_id, year, qty, origin,
                     f'Carrier custody reserved for freight manifest #{mid}; destination #{dest}.')
                )
            db.execute(
                '''INSERT INTO freight_transit_events(manifest,year,event_code,detail)
                   VALUES(?,?,'DISPATCHED',?)''',
                (mid, year, f'{qty} {cargo} via {carrier} from #{origin} to #{dest} (ETA {eta}).'),
            )
            if toll > 0:
                bridge_site=min(origin,dest)
                db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (toll,bridge_site))
                db.execute('UPDATE toll_bridges SET revenue_total=revenue_total+? WHERE first_site=? AND second_site=?',
                           (toll,bridge_site,max(origin,dest)))
                db.execute(
                    '''INSERT INTO freight_transit_events(manifest,year,event_code,detail)
                       VALUES(?,?,'TOLL_CLEARED',?)''',
                    (mid, year, f'Paid toll {toll} between #{origin} and #{dest}.'),
                )
            from mandate_sim.economy import spatial_freight
            spatial_freight.assign_manifest(db,mid,origin,dest,qty,year)
        elif toll:
            db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (toll,origin))


def _settle_open_manifests(db, year, seed):
    """Advance delayed or arriving freight manifests and reconcile spoilage/loss."""
    from mandate_sim.economy import spatial_freight
    rows = db.execute(
        '''SELECT id,origin_site,dest_site,material_lot,cargo_kind,quantity,spoiled_qty,
                  eta_year,delay_penalty,carrier_kind
           FROM freight_manifests
           WHERE status IN ('in_transit','delayed') AND eta_year<=?
           ORDER BY eta_year,id''',
        (year,),
    ).fetchall()
    for mid, origin, dest, lot_id, cargo, qty, prior_spoil, eta, prev_delay, carrier in rows:
        rng = rng_for(seed, 'freight-settle', mid, year)
        remaining=max(0,qty-prior_spoil)
        result = _assess_transit(db, origin, dest, cargo, remaining, carrier, year, rng)
        if result.lost:
            _settle_lot_custody(db, mid, year, origin, 0, 'lost',
                                f'Freight manifest #{mid} lost in transit.')
            db.execute(
                '''UPDATE freight_manifests
                   SET status='lost',resolved_year=?,spoiled_qty=?,delay_penalty=?
                   WHERE id=?''',
                (year, qty, prev_delay + result.delay_years, mid),
            )
            db.execute(
                '''INSERT INTO freight_transit_events(manifest,year,event_code,detail)
                   VALUES(?,?,'CARGO_LOST',?)''',
                (mid, year, f'Lost remaining {remaining} {cargo} in transit ({result.note}).'),
            )
            spatial_freight.settle_manifest(db,mid)
            continue

        if result.delay_years > 0 and prev_delay < 2:
            new_eta = year + result.delay_years
            if result.spoil_qty:
                _spoil_held_lot(db,mid,year,result.spoil_qty)
                db.execute("INSERT INTO freight_transit_events(manifest,year,event_code,detail) VALUES(?,?,'SPOILAGE_NOTED',?)",
                           (mid,year,f'{result.spoil_qty} {cargo} spoiled while delayed.'))
            db.execute(
                '''UPDATE freight_manifests
                   SET status='delayed',eta_year=?,delay_penalty=?,spoiled_qty=spoiled_qty+?
                   WHERE id=?''',
                (new_eta, prev_delay + result.delay_years,result.spoil_qty, mid),
            )
            db.execute(
                '''INSERT INTO freight_transit_events(manifest,year,event_code,detail)
                   VALUES(?,?,'WEATHER_DELAY',?)''',
                (mid, year, f'Delayed to year {new_eta} ({result.note}).'),
            )
            spatial_freight.settle_manifest(db,mid)
            continue

        delivered = max(0, remaining - result.spoil_qty)
        total_spoil=prior_spoil+result.spoil_qty
        final_status = 'partial_loss' if total_spoil > 0 else 'delivered'
        db.execute(
            '''UPDATE freight_manifests
               SET status=?,resolved_year=?,delivered_qty=?,spoiled_qty=?
               WHERE id=?''',
            (final_status, year, delivered, total_spoil, mid),
        )
        _settle_lot_custody(db, mid, year, dest, delivered, 'delivered',
                            f'Freight manifest #{mid} delivered to site #{dest}.')
        if result.spoil_qty > 0:
            db.execute(
                '''INSERT INTO freight_transit_events(manifest,year,event_code,detail)
                   VALUES(?,?,'SPOILAGE_NOTED',?)''',
                (mid, year, f'{result.spoil_qty} {cargo} spoiled during transit.'),
            )
        db.execute(
            '''INSERT INTO freight_transit_events(manifest,year,event_code,detail)
               VALUES(?,?,'DELIVERED',?)''',
            (mid, year, f'Delivered {delivered}/{qty} {cargo} to site #{dest}.'),
        )
        spatial_freight.settle_manifest(db,mid)


def _spoil_held_lot(db,manifest,year,loss):
    row=db.execute('''SELECT l.id,l.current_site,l.remaining_qty FROM freight_lot_holds h
        JOIN material_lots l ON l.id=h.lot WHERE h.manifest=? AND h.released_year IS NULL''',(manifest,)).fetchone()
    if row is None:
        return
    lot,site,remaining=row
    if loss>remaining:
        raise ValueError('Delayed freight spoilage exceeds held stock')
    if loss and db.execute('''UPDATE material_lots SET spoiled_qty=spoiled_qty+?,remaining_qty=remaining_qty-?,
        status=CASE WHEN remaining_qty=? THEN 'exhausted' ELSE 'partial' END WHERE id=? AND remaining_qty>=?''',
        (loss,loss,loss,lot,loss)).rowcount:
        db.execute("INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note) VALUES(?,?,'spoiled',?,?,?)",
                   (lot,year,loss,site,f'Delayed freight manifest #{manifest} storage loss.'))


def _settle_lot_custody(db, manifest, year, destination, delivered, disposition, note):
    """Release a held physical lot exactly once, recording destruction first.

    A partial loss is a real reduction in the lot's remaining quantity; an
    intact arrival merely changes its site.  The function is deliberately a
    no-op for older abstract manifests that have no linked material lot.
    """
    hold = db.execute(
        '''SELECT h.lot,h.held_qty,l.remaining_qty,l.consumed_qty,l.spoiled_qty,l.initial_qty
           FROM freight_lot_holds h JOIN material_lots l ON l.id=h.lot
           WHERE h.manifest=? AND h.released_year IS NULL''', (manifest,)
    ).fetchone()
    if not hold:
        return
    lot, held, remaining, consumed, spoiled, initial = hold
    if delivered<0 or delivered>remaining or remaining>held:
        raise ValueError('Freight arrival does not match remaining held stock')
    # Losses already recorded during delays must not be charged twice.
    loss = remaining-delivered
    remaining -= loss
    spoiled += loss
    status = 'exhausted' if remaining == 0 else ('partial' if remaining < initial else 'available')
    db.execute('''UPDATE material_lots SET current_site=?,remaining_qty=?,spoiled_qty=?,status=? WHERE id=?''',
               (destination, remaining, spoiled, status, lot))
    if loss:
        db.execute('''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                       VALUES(?,?,'spoiled',?,?,?)''', (lot, year, loss, destination, note))
    if delivered:
        db.execute('''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                       VALUES(?,?,'transferred',?,?,?)''', (lot, year, delivered, destination, note))
    db.execute('''UPDATE freight_lot_holds SET released_year=?,disposition=? WHERE manifest=?''',
               (year, disposition, manifest))


def step_freight(db, year, seed):
    """Dispatch new freight manifests and settle due cargo."""
    # Additive guard for saves created before freight gained physical custody.
    from mandate_sim.runtime.schema_migrations import execute_script
    if _has_table(db, 'material_lots'):
        execute_script(db, HOLD_MIGRATION_SCHEMA)
    _dispatch_new_manifests(db, year, seed)
    _settle_open_manifests(db, year, seed)
    from mandate_sim.economy import market_clearing
    market_clearing.settle_delivery_contracts(db,year)


def step(world, year):
    if not rules.get(world.db, 'freight-network-enabled'):
        step_arrivals(world,year)
        return
    step_freight(world.db, year, world.seed)


def step_arrivals(world,year):
    """Resolve previous-year physical shipments before market prices are read."""
    from mandate_sim.economy import market_clearing
    _settle_open_manifests(world.db,year,world.seed)
    market_clearing.settle_delivery_contracts(world.db,year)


def step_dispatch(world,year):
    """Ordinary freight takes unreserved surplus after commercial matching."""
    if rules.get(world.db,'freight-network-enabled'):
        _dispatch_new_manifests(world.db,year,world.seed)


def inspect(db, page=1):
    """Display freight manifests ordered by latest dispatch."""
    for mid, orig, dest, cargo, qty, deliv, sp, status in page_rows(
        db,
        '''SELECT id,origin_site,dest_site,cargo_kind,quantity,delivered_qty,spoiled_qty,status
           FROM freight_manifests ORDER BY dispatched_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Manifest #{mid} | #{orig}->{dest} | {cargo} {deliv}/{qty} '
            f'(spoiled {sp}) | {status}'
        )
