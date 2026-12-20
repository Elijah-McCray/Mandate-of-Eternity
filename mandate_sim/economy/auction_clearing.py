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
from mandate_sim.economy import person_cash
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
CREATE TABLE auction_bid_funds(
    bid INTEGER PRIMARY KEY REFERENCES auction_escrow_bids(id),
    household INTEGER NOT NULL REFERENCES households(id),
    held_amount INTEGER NOT NULL CHECK(held_amount>0),
    settled_amount INTEGER NOT NULL DEFAULT 0 CHECK(settled_amount>=0 AND settled_amount<=held_amount),
    released_amount INTEGER NOT NULL DEFAULT 0 CHECK(released_amount>=0 AND released_amount<=held_amount),
    CHECK(settled_amount+released_amount<=held_amount)
);
CREATE TABLE auction_public_records(
    id INTEGER PRIMARY KEY, lot INTEGER NOT NULL UNIQUE REFERENCES auction_escrow_lots(id), year INTEGER NOT NULL,
    listing_text TEXT NOT NULL, observed_appraisal INTEGER NOT NULL CHECK(observed_appraisal>0),
    observed_competition INTEGER NOT NULL CHECK(observed_competition>=0), hammer_price INTEGER,
    result_label TEXT NOT NULL CHECK(result_label IN ('sold','unsold'))
);
CREATE INDEX auction_public_year ON auction_public_records(year DESC,id DESC);
"""

MATERIAL_CUSTODY_SCHEMA = """
CREATE TABLE auction_material_custody(
    auction INTEGER PRIMARY KEY REFERENCES auction_escrow_lots(id),
    material_lot INTEGER NOT NULL REFERENCES material_lots(id),
    owner_person INTEGER NOT NULL REFERENCES people(id), acquired_year INTEGER NOT NULL,
    released_year INTEGER, CHECK(released_year IS NULL OR released_year>=acquired_year)
);
CREATE UNIQUE INDEX auction_material_active_owner ON auction_material_custody(material_lot) WHERE released_year IS NULL;
CREATE INDEX auction_item_open_lookup ON auction_escrow_lots(item_kind,item_ref,status);
"""

PRIVATE_TITLE_SCHEMA = """
CREATE TABLE auction_material_title_events(
    id INTEGER PRIMARY KEY, custody INTEGER NOT NULL REFERENCES auction_material_custody(auction),
    year INTEGER NOT NULL, prior_owner INTEGER NOT NULL REFERENCES people(id),
    heir INTEGER REFERENCES people(id), settlement INTEGER NOT NULL REFERENCES settlements(id),
    quantity INTEGER NOT NULL CHECK(quantity>=0),
    disposition TEXT NOT NULL CHECK(disposition IN ('inherited','escheated','exhausted')),
    CHECK((disposition='inherited')=(heir IS NOT NULL)), CHECK(heir IS NULL OR heir<>prior_owner)
);
CREATE INDEX private_title_history ON auction_material_title_events(custody,id DESC);
CREATE VIEW current_private_material_owners AS
    SELECT c.auction AS custody,c.material_lot,
        coalesce((SELECT e.heir FROM auction_material_title_events e WHERE e.custody=c.auction
                   ORDER BY e.id DESC LIMIT 1),c.owner_person) AS owner_person,
        c.acquired_year
    FROM auction_material_custody c WHERE c.released_year IS NULL;
CREATE TABLE auction_material_listings(
    auction INTEGER PRIMARY KEY REFERENCES auction_escrow_lots(id),
    listed_quantity INTEGER NOT NULL CHECK(listed_quantity>0),
    seller_custody INTEGER REFERENCES auction_material_custody(auction),
    seller_person INTEGER REFERENCES people(id),
    decision_note TEXT NOT NULL,
    CHECK((seller_custody IS NULL)=(seller_person IS NULL))
);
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


def _ensure_fund_schema(db):
    """Add escrow funding/public outcome evidence to saves with older auctions."""
    from mandate_sim.runtime.schema_migrations import execute_script
    execute_script(db, '''
    CREATE TABLE IF NOT EXISTS auction_bid_funds(
        bid INTEGER PRIMARY KEY REFERENCES auction_escrow_bids(id), household INTEGER NOT NULL REFERENCES households(id),
        held_amount INTEGER NOT NULL CHECK(held_amount>0), settled_amount INTEGER NOT NULL DEFAULT 0 CHECK(settled_amount>=0 AND settled_amount<=held_amount),
        released_amount INTEGER NOT NULL DEFAULT 0 CHECK(released_amount>=0 AND released_amount<=held_amount),
        CHECK(settled_amount+released_amount<=held_amount));
    CREATE TABLE IF NOT EXISTS auction_public_records(
        id INTEGER PRIMARY KEY, lot INTEGER NOT NULL UNIQUE REFERENCES auction_escrow_lots(id), year INTEGER NOT NULL,
        listing_text TEXT NOT NULL, observed_appraisal INTEGER NOT NULL CHECK(observed_appraisal>0),
        observed_competition INTEGER NOT NULL CHECK(observed_competition>=0), hammer_price INTEGER,
        result_label TEXT NOT NULL CHECK(result_label IN ('sold','unsold')));
    CREATE INDEX IF NOT EXISTS auction_public_year ON auction_public_records(year DESC,id DESC);
    ''')


def _digest(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def settle_private_titles(db,year):
    """Close exhausted ownership or transfer an intact indivisible lot to a real heir.

    Title history preserves the original auction purchaser. Storage location
    does not move merely because a child or surviving partner inherits it.
    """
    rows=db.execute('''SELECT o.custody,o.owner_person,l.current_site,l.remaining_qty,p.death
        FROM current_private_material_owners o JOIN material_lots l ON l.id=o.material_lot
        JOIN people p ON p.id=o.owner_person WHERE p.death IS NOT NULL OR l.remaining_qty=0
        ORDER BY o.custody''').fetchall()
    for custody,owner,site,qty,death in rows:
        heir=None
        if qty:
            child=db.execute('''SELECT id FROM people WHERE death IS NULL AND (mother=? OR father=?)
                ORDER BY birth,id LIMIT 1''',(owner,owner)).fetchone()
            if child is None:
                child=db.execute('''SELECT p.id FROM households h JOIN people p ON p.id=
                    CASE WHEN h.founder=? THEN h.partner ELSE h.founder END
                    JOIN household_members m ON m.household=h.id AND m.person=p.id AND m.departed IS NULL
                    WHERE h.dissolved IS NULL AND p.death IS NULL AND ? IN (h.founder,h.partner)
                    ORDER BY h.founded DESC,h.id LIMIT 1''',(owner,owner)).fetchone()
            heir=child[0] if child else None
        disposition='inherited' if heir is not None else ('escheated' if qty else 'exhausted')
        db.execute('''INSERT INTO auction_material_title_events(custody,year,prior_owner,heir,settlement,quantity,disposition)
            VALUES(?,?,?,?,?,?,?)''',(custody,year,owner,heir,site,qty,disposition))
        if heir is None:
            db.execute('UPDATE auction_material_custody SET released_year=? WHERE auction=? AND released_year IS NULL',
                       (year,custody))


def list_private_material(db,year,site,custody,seller,appraised,reserve):
    """Register the verified current owner's listing without moving the title."""
    row=db.execute('''SELECT l.id,l.remaining_qty,l.grade FROM current_private_material_owners o
        JOIN material_lots l ON l.id=o.material_lot JOIN people p ON p.id=o.owner_person
        WHERE o.custody=? AND o.owner_person=? AND p.death IS NULL AND p.home=? AND ?-p.birth>=18
          AND l.current_site=? AND l.remaining_qty>0
          AND NOT EXISTS(SELECT 1 FROM auction_escrow_lots a WHERE a.item_kind='material_lot' AND a.item_ref=l.id AND a.status='open')
          AND NOT EXISTS(SELECT 1 FROM market_sell_lots m WHERE m.lot=l.id AND m.released_year IS NULL)
          AND NOT EXISTS(SELECT 1 FROM freight_lot_holds f WHERE f.lot=l.id AND f.released_year IS NULL)''',
        (custody,seller,site,year,site)).fetchone()
    if row is None or appraised<1 or reserve<1:
        return None
    lot,qty,grade=row
    value=max(6,grade*qty//25+4)
    digest=_digest({'private_custody':custody,'seller':seller,'lot':lot,'year':year})
    auction=db.execute('''INSERT OR IGNORE INTO auction_escrow_lots(settlement,item_kind,item_ref,opened_year,closes_year,
        true_value,appraised_value,reserve_price,lot_digest,status)
        VALUES(?,'material_lot',?,?,?,?,?,?,?,'open')''',(site,lot,year,year+1,value,appraised,reserve,digest))
    if not auction.rowcount:
        return None
    db.execute('INSERT INTO auction_material_listings VALUES(?,?,?,?,?)',
               (auction.lastrowid,qty,custody,seller,'Verified adult owner listed existing private stock.'))
    return auction.lastrowid


def _list_new_lots(db, year, seed):
    """Open escrow-backed auctions for available material lots and tracked artifacts."""
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id').fetchall()]
    for site in sites:
        rng = rng_for(seed, 'auction-open', site, year)
        if rng.randrange(100) >= 24:
            continue
        private=db.execute('''SELECT o.custody,o.owner_person,l.grade,l.remaining_qty
            FROM current_private_material_owners o JOIN material_lots l ON l.id=o.material_lot
            JOIN people p ON p.id=o.owner_person WHERE l.current_site=? AND p.home=? AND p.death IS NULL
                AND ?-p.birth>=18 AND l.remaining_qty>0
                AND NOT EXISTS(SELECT 1 FROM auction_escrow_lots a WHERE a.item_kind='material_lot' AND a.item_ref=l.id AND a.status='open')
            ORDER BY coalesce((SELECT savings FROM household_budgets b WHERE b.head_person=p.id),
                     (SELECT amount FROM personal_savings s WHERE s.person=p.id),0),o.custody LIMIT 1''',(site,site,year)).fetchone()
        if private:
            custody,seller,grade,qty=private
            value=max(6,grade*qty//25+4)
            intent=rng_for(seed,'private-auction-intent',custody,seller,year)
            if person_cash.balance(db,seller)<value and intent.randrange(100)<35:
                appraisal=max(2,value+intent.randint(-max(2,value//5),max(2,value//5)))
                if list_private_material(db,year,site,custody,seller,appraisal,max(2,appraisal*7//10)):
                    continue
        chosen = None
        if _has_table(db, 'tracked_artifacts') and rng.randrange(100) < 40:
            row = db.execute(
                '''SELECT id,grade FROM tracked_artifacts
                   WHERE current_site=? AND holder_person IS NULL AND status IN ('intact','worn','relic')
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
                '''SELECT id,grade,remaining_qty FROM available_material_lots
                   WHERE current_site=? AND remaining_qty>0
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
        auction=db.execute(
            '''INSERT OR IGNORE INTO auction_escrow_lots
               (settlement,item_kind,item_ref,opened_year,closes_year,true_value,
                appraised_value,reserve_price,lot_digest,status)
               VALUES(?,?,?,?,?,?,?,?,?,'open')''',
            (site, kind, ref_id, year, year + 1, true_val, appraised, reserve, digest),
        )
        if auction.rowcount and kind=='material_lot':
            qty=db.execute('SELECT remaining_qty FROM material_lots WHERE id=?',(ref_id,)).fetchone()[0]
            db.execute('INSERT INTO auction_material_listings VALUES(?,?,NULL,NULL,?)',
                       (auction.lastrowid,qty,'Settlement listed existing available stock.'))


def _place_bids(db, year, seed):
    """Collect bounded bids from living residents for open lots."""
    lots = db.execute(
        '''SELECT a.id,a.settlement,a.appraised_value,a.reserve_price,l.seller_person
           FROM auction_escrow_lots a LEFT JOIN auction_material_listings l ON l.auction=a.id
           WHERE a.status='open' ORDER BY a.id'''
    ).fetchall()
    for lot_id, site, appraised, reserve, seller in lots:
        bidders = db.execute(
            '''SELECT p.id,p.realm,p.ambition,m.household FROM people p
               JOIN household_members m ON m.person=p.id AND m.departed IS NULL
               JOIN households h ON h.id=m.household AND h.dissolved IS NULL
               WHERE p.death IS NULL AND p.home=? AND (?-p.birth)>=18 AND h.savings>=?
                 AND (? IS NULL OR (p.id<>? AND NOT EXISTS(SELECT 1 FROM household_members s
                      WHERE s.person=? AND s.departed IS NULL AND s.household=m.household)))
               ORDER BY p.realm DESC,(p.id*48271+?*69621)%2147483647,p.id LIMIT 6''',
            (site, year, reserve,seller,seller,seller,year),
        ).fetchall()
        for pid, realm, amb, household in bidders:
            rng = rng_for(seed, 'auction-bid', lot_id, pid, year)
            if rng.randrange(100) >= 35 + min(30, realm * 5):
                continue
            offer = max(
                1,
                appraised + rng.randint(-max(2, appraised // 4), max(2, appraised // 3))
                + (amb - 50) // 15,
            )
            # Funds are held before the bid becomes visible.  This means the
            # same household cannot win several auctions using one coin purse.
            bid = db.execute(
                '''INSERT OR IGNORE INTO auction_escrow_bids
                   (lot,bidder,year,amount,escrow_state)
                   VALUES(?,?,?,?,'held')''',
                (lot_id, pid, year, offer),
            )
            if not bid.rowcount:
                continue
            held = db.execute('''UPDATE households SET savings=savings-? WHERE id=? AND savings>=?''',
                              (offer, household, offer)).rowcount
            if not held:
                db.execute("DELETE FROM auction_escrow_bids WHERE lot=? AND bidder=?", (lot_id, pid))
                continue
            db.execute('INSERT INTO auction_bid_funds(bid,household,held_amount) VALUES(?,?,?)',
                       (bid.lastrowid, household, offer))


def _refund_bid(db, bid_id, year):
    fund = db.execute('''SELECT f.household,f.held_amount-f.released_amount-f.settled_amount,h.dissolved,b.bidder
        FROM auction_bid_funds f JOIN households h ON h.id=f.household JOIN auction_escrow_bids b ON b.id=f.bid
        WHERE f.bid=?''', (bid_id,)).fetchone()
    if not fund or fund[1]<=0:
        return
    if not db.execute('UPDATE auction_bid_funds SET released_amount=released_amount+? WHERE bid=? AND held_amount-released_amount-settled_amount>=?',
                      (fund[1],bid_id,fund[1])).rowcount:
        raise ValueError('Auction refund exceeds remaining escrow')
    if fund[2] is None:
        db.execute('UPDATE households SET savings=savings+? WHERE id=?', (fund[1],fund[0]))
    elif not person_cash.credit(db,fund[3],fund[1],year=year,source=f'Auction refund #{bid_id} after household closure'):
        raise ValueError('Closed household auction refund has no recipient')


def _clear_lot(db, lot_id, site, reserve, year):
    """Deterministically settle one due auction lot using highest bid then earliest ID."""
    listing=db.execute('SELECT listed_quantity,seller_custody,seller_person FROM auction_material_listings WHERE auction=?',(lot_id,)).fetchone()
    seller=listing[2] if listing else None
    bids = db.execute(
        '''SELECT b.id,b.bidder,b.amount FROM auction_escrow_bids b
           JOIN auction_bid_funds f ON f.bid=b.id JOIN people p ON p.id=b.bidder
           WHERE b.lot=? AND b.escrow_state='held' AND f.held_amount=b.amount
            AND f.released_amount=0 AND f.settled_amount=0 AND p.death IS NULL
            AND (? IS NULL OR (p.id<>? AND NOT EXISTS(SELECT 1 FROM household_members m
                WHERE m.person=? AND m.departed IS NULL AND m.household=f.household)))
           ORDER BY b.amount DESC,b.id ASC''',
        (lot_id,seller,seller,seller),
    ).fetchall()
    item_kind, item_ref = db.execute('SELECT item_kind,item_ref FROM auction_escrow_lots WHERE id=?', (lot_id,)).fetchone()
    if item_kind == 'material_lot':
        item_valid = db.execute('''SELECT l.remaining_qty FROM material_lots l WHERE l.id=? AND l.current_site=? AND l.remaining_qty>0
               AND NOT EXISTS(SELECT 1 FROM freight_lot_holds f WHERE f.lot=l.id AND f.released_year IS NULL)
               AND NOT EXISTS(SELECT 1 FROM market_sell_lots h WHERE h.lot=l.id AND h.released_year IS NULL)''', (item_ref,site)).fetchone()
        owner=db.execute('SELECT custody,owner_person FROM current_private_material_owners WHERE material_lot=?',(item_ref,)).fetchone()
        if item_valid and listing and item_valid[0]!=listing[0]:
            item_valid=None
        if seller is None:
            item_valid=item_valid if owner is None else None
        elif owner!=(listing[1],seller) or not db.execute('SELECT 1 FROM people WHERE id=? AND death IS NULL',(seller,)).fetchone():
            item_valid=None
    else:
        item_valid = db.execute("SELECT 1 FROM tracked_artifacts WHERE id=? AND current_site=? AND holder_person IS NULL AND status<>'destroyed'", (item_ref,site)).fetchone()
    held_bids = db.execute("SELECT id,bidder,amount FROM auction_escrow_bids WHERE lot=? AND escrow_state='held'", (lot_id,)).fetchall()
    if not bids or not item_valid or bids[0][2] < reserve:
        for bid_id, _, amount in held_bids:
            _refund_bid(db, bid_id,year)
        db.execute(
            "UPDATE auction_escrow_bids SET escrow_state='released' WHERE lot=? AND escrow_state='held'",
            (lot_id,),
        )
        return AuctionOutcome('unsold', None, None, None)
    top_id, top_bidder, top_amount = bids[0]
    if item_kind == 'material_lot':
        if seller is not None and not db.execute('UPDATE auction_material_custody SET released_year=? WHERE auction=? AND released_year IS NULL',
                                                  (year,listing[1])).rowcount:
            raise ValueError('Private auction no longer owns its listed lot')
        db.execute('INSERT INTO auction_material_custody(auction,material_lot,owner_person,acquired_year) VALUES(?,?,?,?)',
                   (lot_id,item_ref,top_bidder,year))
    else:
        db.execute('UPDATE tracked_artifacts SET holder_person=? WHERE id=?', (top_bidder,item_ref))

    db.execute(
        "UPDATE auction_escrow_bids SET escrow_state='settled' WHERE id=?",
        (top_id,),
    )
    # All non-winning escrow is returned at clearing; winner escrow is the
    # payment credited to the seller settlement below.
    for bid_id, _, amount in held_bids:
        if bid_id == top_id:
            continue
        _refund_bid(db, bid_id,year)
    db.execute('UPDATE auction_bid_funds SET settled_amount=held_amount WHERE bid=?', (top_id,))
    db.execute(
        "UPDATE auction_escrow_bids SET escrow_state='released' WHERE lot=? AND id<>? AND escrow_state='held'",
        (lot_id, top_id),
    )
    if seller is not None:
        if not person_cash.credit(db,seller,top_amount,year=year,source=f'Private material auction #{lot_id}'):
            raise ValueError('Private auction seller has no cash account')
    elif not db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',(top_amount,site)).rowcount:
        raise ValueError('Auction settlement has no municipal cash account')
    return AuctionOutcome('sold', top_id, top_bidder, top_amount)


def _settle_due_lots(db, year):
    rows = db.execute(
        '''SELECT id,settlement,reserve_price FROM auction_escrow_lots
           WHERE status='open' AND closes_year<=?
           ORDER BY closes_year,id''',
        (year,),
    ).fetchall()
    for lot_id, site, reserve in rows:
        outcome = _clear_lot(db, lot_id, site, reserve, year)
        db.execute(
            '''UPDATE auction_escrow_lots
               SET status=?,winning_bid=?,winner_person=?,hammer_price=?
               WHERE id=?''',
            (outcome.status, outcome.winning_bid, outcome.winner, outcome.hammer_price, lot_id),
        )
        appraised, opened = db.execute('SELECT appraised_value,opened_year FROM auction_escrow_lots WHERE id=?',
                                       (lot_id,)).fetchone()
        competition = len(db.execute('SELECT id FROM auction_escrow_bids WHERE lot=?', (lot_id,)).fetchall())
        db.execute('''INSERT OR IGNORE INTO auction_public_records
                      (lot,year,listing_text,observed_appraisal,observed_competition,hammer_price,result_label)
                      VALUES(?,?,?,?,?,?,?)''',
                   (lot_id, year, f'Public listing opened in year {opened}; appraisal is an estimate.', appraised,
                    competition, outcome.hammer_price, outcome.status))


def step_auctions(db, year, seed):
    """Open new escrow-backed auctions, accept bids, and clear due lots."""
    _ensure_fund_schema(db)
    settle_private_titles(db,year)
    _list_new_lots(db, year, seed)
    _place_bids(db, year, seed)
    _settle_due_lots(db, year)


def step(world, year):
    if not rules.get(world.db, 'auction-clearing-enabled'):
        settle_private_titles(world.db,year)
        _settle_due_lots(world.db,year)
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
