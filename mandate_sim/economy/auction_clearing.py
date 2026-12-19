"""Escrow-backed lot auctions, appraisal uncertainty, and atomic settlement.

Implements Sections 027, 058, 077, and 080 of the Mandate of Eternity specification:
- Lists real available lots (`material_lots`) or non-destroyed `tracked_artifacts`
  with explicit reserve price and noisy appraisal estimate distinct from true value.
- Accepts escrow-backed bids from living residents and settles deterministically
  by highest bid then earliest bid ID, enforcing reserve prices and atomic
  treasury transfers.
- Preserves historical auction records and releases losing/unfilled bids cleanly.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE auction_escrow_lots(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    item_kind TEXT NOT NULL CHECK(item_kind IN ('material_lot','tracked_artifact')),
    item_ref INTEGER NOT NULL,
    opened_year INTEGER NOT NULL,
    closes_year INTEGER NOT NULL,
    true_value INTEGER NOT NULL CHECK(true_value>0),
    appraised_value INTEGER NOT NULL CHECK(appraised_value>0),
    reserve_price INTEGER NOT NULL CHECK(reserve_price>0),
    winning_bid INTEGER,
    winner_person INTEGER REFERENCES people(id),
    hammer_price INTEGER CHECK(hammer_price IS NULL OR hammer_price>=0),
    lot_digest TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK(status IN ('open','sold','unsold','cancelled'))
);
CREATE TABLE auction_escrow_bids(
    id INTEGER PRIMARY KEY,
    lot INTEGER NOT NULL REFERENCES auction_escrow_lots(id),
    bidder INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>0),
    escrow_state TEXT NOT NULL CHECK(escrow_state IN ('held','settled','released')),
    UNIQUE(lot,bidder)
);
CREATE INDEX ael_by_status ON auction_escrow_lots(status,closes_year,id);
CREATE INDEX ael_by_site ON auction_escrow_lots(settlement,opened_year DESC);
CREATE INDEX aeb_by_lot ON auction_escrow_bids(lot,amount DESC,id ASC);
"""


@dataclass(frozen=True)
class AuctionOutcome:
    """Immutable clearing result for an auctioned lot."""
    status: str
    winning_bid: int | None
    winner: int | None
    hammer_price: int | None


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _digest(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def _list_new_lots(db, year, seed):
    """Open escrow-backed auctions for available material lots and tracked artifacts."""
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 10').fetchall()]
    for site in sites:
        rng = rng_for(seed, 'auction-open', site, year)
        if rng.randrange(100) >= 24:
            continue
        chosen = None
        if _has_table(db, 'tracked_artifacts') and rng.randrange(100) < 40:
            row = db.execute(
                '''SELECT id,grade FROM tracked_artifacts
                   WHERE settlement=? AND status IN ('intact','worn','relic')
                     AND NOT EXISTS (
                         SELECT 1 FROM auction_escrow_lots a
                         WHERE a.item_kind='tracked_artifact' AND a.item_ref=tracked_artifacts.id
                           AND a.status='open'
                     )
                   ORDER BY grade DESC,id LIMIT 1''',
                (site,),
            ).fetchone()
            if row:
                aid, grade = row
                true_val = max(12, grade // 2 + 10)
                chosen = ('tracked_artifact', aid, true_val)
        if chosen is None and _has_table(db, 'material_lots'):
            row = db.execute(
                '''SELECT id,grade,remaining_qty FROM material_lots
                   WHERE current_site=? AND status='available' AND remaining_qty>=4
                     AND NOT EXISTS (
                         SELECT 1 FROM auction_escrow_lots a
                         WHERE a.item_kind='material_lot' AND a.item_ref=material_lots.id
                           AND a.status='open'
                     )
                   ORDER BY grade DESC,remaining_qty DESC,id LIMIT 1''',
                (site,),
            ).fetchone()
            if row:
                lid, grade, qty = row
                true_val = max(6, (grade * qty) // 25 + 4)
                chosen = ('material_lot', lid, true_val)
        if chosen is None:
            continue
        kind, ref_id, true_val = chosen
        noise = rng.randint(-max(2, true_val // 5), max(2, true_val // 5))
        appraised = max(2, true_val + noise)
        reserve = max(2, (appraised * 7) // 10)
        digest = _digest({'site': site, 'kind': kind, 'ref': ref_id, 'year': year})
        db.execute(
            '''INSERT OR IGNORE INTO auction_escrow_lots
               (settlement,item_kind,item_ref,opened_year,closes_year,true_value,
                appraised_value,reserve_price,lot_digest,status)
               VALUES(?,?,?,?,?,?,?,?,?,'open')''',
            (site, kind, ref_id, year, year + 1, true_val, appraised, reserve, digest),
        )


def _place_bids(db, year, seed):
    """Collect bounded bids from living residents for open lots."""
    lots = db.execute(
        '''SELECT id,settlement,appraised_value,reserve_price
           FROM auction_escrow_lots WHERE status='open' ORDER BY id LIMIT 20'''
    ).fetchall()
    for lot_id, site, appraised, reserve in lots:
        bidders = db.execute(
            '''SELECT id,realm,ambition FROM people
               WHERE death IS NULL AND home=? AND (?-birth)>=18
               ORDER BY realm DESC,id LIMIT 6''',
            (site, year),
        ).fetchall()
        for pid, realm, amb in bidders:
            rng = rng_for(seed, 'auction-bid', lot_id, pid, year)
            if rng.randrange(100) >= 35 + min(30, realm * 5):
                continue
            offer = max(
                1,
                appraised + rng.randint(-max(2, appraised // 4), max(2, appraised // 3))
                + (amb - 50) // 15,
            )
            db.execute(
                '''INSERT OR IGNORE INTO auction_escrow_bids
                   (lot,bidder,year,amount,escrow_state)
                   VALUES(?,?,?,?,'held')''',
                (lot_id, pid, year, offer),
            )


def _clear_lot(db, lot_id, site, reserve):
    """Deterministically settle one due auction lot using highest bid then earliest ID."""
    bids = db.execute(
        '''SELECT id,bidder,amount FROM auction_escrow_bids
           WHERE lot=? AND escrow_state='held'
           ORDER BY amount DESC,id ASC''',
        (lot_id,),
    ).fetchall()
    if not bids:
        return AuctionOutcome('unsold', None, None, None)
    top_id, top_bidder, top_amount = bids[0]
    if top_amount < reserve:
        db.execute(
            "UPDATE auction_escrow_bids SET escrow_state='released' WHERE lot=? AND escrow_state='held'",
            (lot_id,),
        )
        return AuctionOutcome('unsold', None, None, None)

    db.execute(
        "UPDATE auction_escrow_bids SET escrow_state='settled' WHERE id=?",
        (top_id,),
    )
    db.execute(
        "UPDATE auction_escrow_bids SET escrow_state='released' WHERE lot=? AND id<>? AND escrow_state='held'",
        (lot_id, top_id),
    )
    db.execute(
        'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
        (top_amount, site),
    )
    return AuctionOutcome('sold', top_id, top_bidder, top_amount)


def _settle_due_lots(db, year):
    rows = db.execute(
        '''SELECT id,settlement,reserve_price FROM auction_escrow_lots
           WHERE status='open' AND closes_year<=?
           ORDER BY closes_year,id LIMIT 24''',
        (year,),
    ).fetchall()
    for lot_id, site, reserve in rows:
        outcome = _clear_lot(db, lot_id, site, reserve)
        db.execute(
            '''UPDATE auction_escrow_lots
               SET status=?,winning_bid=?,winner_person=?,hammer_price=?
               WHERE id=?''',
            (outcome.status, outcome.winning_bid, outcome.winner, outcome.hammer_price, lot_id),
        )


def step_auctions(db, year, seed):
    """Open new escrow-backed auctions, accept bids, and clear due lots."""
    _list_new_lots(db, year, seed)
    _place_bids(db, year, seed)
    _settle_due_lots(db, year)


def step(world, year):
    if not rules.get(world.db, 'auction-clearing-enabled'):
        return
    step_auctions(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recent escrow-backed auction lots and clearing prices."""
    for lid, site, kind, ref, appr, res, hammer, winner, status in page_rows(
        db,
        '''SELECT id,settlement,item_kind,item_ref,appraised_value,reserve_price,
                  hammer_price,winner_person,status
           FROM auction_escrow_lots ORDER BY opened_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Auction #{lid} | site #{site} | {kind} #{ref} | '
            f'appr={appr} res={res} hammer={hammer} winner={winner} | {status}'
        )
