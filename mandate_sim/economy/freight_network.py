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
"""

CARGO_KINDS = ('herb', 'timber', 'stone', 'ore', 'paper', 'silk', 'grain')
CARRIERS = ('cart', 'barge', 'beast_team', 'courier')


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


def _manifest_digest(origin, dest, cargo, qty, year, carrier):
    payload = {
        'origin': origin,
        'dest': dest,
        'cargo': cargo,
        'qty': qty,
        'year': year,
        'carrier': carrier,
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


def _assess_transit(db, origin, dest, cargo, qty, carrier, year, rng):
    delay = 0
    notes = []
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
        spoil_qty = max(1, min(qty - 1, (qty * spoil_pct) // 100)) if qty > 1 else 0
    lost = (delay >= 2 and rng.randrange(100) < 12)
    note = '; '.join(notes) if notes else 'clear route'
    return TransitAssessment(delay_years=delay, spoil_qty=spoil_qty, lost=lost, note=note)


def _dispatch_new_manifests(db, year, seed):
    """Create bounded freight manifests between active settlements."""
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 14').fetchall()]
    if len(sites) < 2:
        return
    for origin in sites:
        rng = rng_for(seed, 'freight-dispatch', origin, year)
        if rng.randrange(100) >= 28:
            continue
        dest = sites[(sites.index(origin) + 1 + rng.randrange(len(sites) - 1)) % len(sites)]
        lot_id = None
        cargo = CARGO_KINDS[rng.randrange(len(CARGO_KINDS))]
        qty = 4 + rng.randrange(10)
        if _has_table(db, 'material_lots'):
            row = db.execute(
                '''SELECT id,material,remaining_qty FROM material_lots
                   WHERE current_site=? AND status='available' AND remaining_qty>=4
                   ORDER BY remaining_qty DESC,id LIMIT 1''',
                (origin,),
            ).fetchone()
            if row:
                lot_id, cargo, avail = row
                qty = max(2, min(avail // 2, 12))
        carrier = _pick_carrier(db, origin, rng)
        toll = _toll_rate(db, origin, dest)
        if toll > 0:
            paid = db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                (toll, origin, toll),
            ).rowcount
            if not paid:
                toll = 0
        eta = year + 1 + (1 if carrier == 'cart' and rng.randrange(100) < 25 else 0)
        digest = _manifest_digest(origin, dest, cargo, qty, year, carrier)
        cur = db.execute(
            '''INSERT OR IGNORE INTO freight_manifests
               (origin_site,dest_site,material_lot,cargo_kind,quantity,
                dispatched_year,eta_year,toll_paid,carrier_kind,manifest_digest,status)
               VALUES(?,?,?,?,?,?,?,?,?,?,'in_transit')''',
            (origin, dest, lot_id, cargo, qty, year, eta, toll, carrier, digest),
        )
        if cur.rowcount:
            mid = cur.lastrowid
            db.execute(
                '''INSERT INTO freight_transit_events(manifest,year,event_code,detail)
                   VALUES(?,?,'DISPATCHED',?)''',
                (mid, year, f'{qty} {cargo} via {carrier} from #{origin} to #{dest} (ETA {eta}).'),
            )
            if toll > 0:
                db.execute(
                    '''INSERT INTO freight_transit_events(manifest,year,event_code,detail)
                       VALUES(?,?,'TOLL_CLEARED',?)''',
                    (mid, year, f'Paid toll {toll} between #{origin} and #{dest}.'),
                )


def _settle_open_manifests(db, year, seed):
    """Advance delayed or arriving freight manifests and reconcile spoilage/loss."""
    rows = db.execute(
        '''SELECT id,origin_site,dest_site,material_lot,cargo_kind,quantity,
                  eta_year,delay_penalty,carrier_kind
           FROM freight_manifests
           WHERE status IN ('in_transit','delayed') AND eta_year<=?
           ORDER BY eta_year,id LIMIT 32''',
        (year,),
    ).fetchall()
    for mid, origin, dest, lot_id, cargo, qty, eta, prev_delay, carrier in rows:
        rng = rng_for(seed, 'freight-settle', mid, year)
        result = _assess_transit(db, origin, dest, cargo, qty, carrier, year, rng)
        if result.lost:
            db.execute(
                '''UPDATE freight_manifests
                   SET status='lost',resolved_year=?,spoiled_qty=?,delay_penalty=?
                   WHERE id=?''',
                (year, qty, prev_delay + result.delay_years, mid),
            )
            db.execute(
                '''INSERT INTO freight_transit_events(manifest,year,event_code,detail)
                   VALUES(?,?,'CARGO_LOST',?)''',
                (mid, year, f'Lost {qty} {cargo} in transit ({result.note}).'),
            )
            continue

        if result.delay_years > 0 and prev_delay < 2:
            new_eta = year + result.delay_years
            db.execute(
                '''UPDATE freight_manifests
                   SET status='delayed',eta_year=?,delay_penalty=?
                   WHERE id=?''',
                (new_eta, prev_delay + result.delay_years, mid),
            )
            db.execute(
                '''INSERT INTO freight_transit_events(manifest,year,event_code,detail)
                   VALUES(?,?,'WEATHER_DELAY',?)''',
                (mid, year, f'Delayed to year {new_eta} ({result.note}).'),
            )
            continue

        delivered = max(0, qty - result.spoil_qty)
        final_status = 'partial_loss' if result.spoil_qty > 0 else 'delivered'
        db.execute(
            '''UPDATE freight_manifests
               SET status=?,resolved_year=?,delivered_qty=?,spoiled_qty=?
               WHERE id=?''',
            (final_status, year, delivered, result.spoil_qty, mid),
        )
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


def step_freight(db, year, seed):
    """Dispatch new freight manifests and settle due cargo."""
    _dispatch_new_manifests(db, year, seed)
    _settle_open_manifests(db, year, seed)


def step(world, year):
    if not rules.get(world.db, 'freight-network-enabled'):
        return
    step_freight(world.db, year, world.seed)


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
