"""Settlement and sect auctions with reserve prices, escrow accounting, and deterministic clearing."""

from mandate_sim.society.society import rng_for
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record
from mandate_sim.world import rules

SCHEMA = """
CREATE TABLE auctions(
    id INTEGER PRIMARY KEY,
    year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    host_org INTEGER REFERENCES organizations(id),
    lot_kind TEXT NOT NULL CHECK(lot_kind IN ('rare_ore','spirit_manual','artifact_lot','charter_right')),
    lot_title TEXT NOT NULL,
    reserve_price INTEGER NOT NULL CHECK(reserve_price>=1),
    winning_bid INTEGER,
    winner_settlement INTEGER REFERENCES settlements(id),
    escrow_held INTEGER NOT NULL DEFAULT 0 CHECK(escrow_held>=0),
    house_fee INTEGER NOT NULL DEFAULT 0 CHECK(house_fee>=0),
    status TEXT NOT NULL CHECK(status IN ('settled','unsold','cancelled')),
    event INTEGER REFERENCES events(id)
);
CREATE TABLE auction_bids(
    id INTEGER PRIMARY KEY,
    auction INTEGER NOT NULL REFERENCES auctions(id),
    bidder_settlement INTEGER NOT NULL REFERENCES settlements(id),
    round_no INTEGER NOT NULL CHECK(round_no>=1),
    amount INTEGER NOT NULL CHECK(amount>=1),
    accepted INTEGER NOT NULL CHECK(accepted IN (0,1))
);
CREATE INDEX auctions_by_year ON auctions(year DESC,id DESC);
CREATE INDEX auctions_by_site ON auctions(settlement,year DESC);
CREATE INDEX auction_bids_by_auction ON auction_bids(auction,round_no,amount DESC);
"""

LOT_KINDS = (
    ('rare_ore', 'Refined Spirit-Veined Ore Lot', 28),
    ('spirit_manual', 'Annotated Cultivation Treatise', 40),
    ('artifact_lot', 'Master-Forged Vessel Lot', 55),
    ('charter_right', 'Seasonal River-Wharf Charter', 34),
)


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    db = world.db
    if not rules.get(db, 'auctions-enabled'):
        return 0
    if year < 3 or year % 3 != 0:
        return 0

    rng = rng_for(world.meta('seed'), 'auctions', year)
    hosts = db.execute(
        '''SELECT
            s.id,
            s.name,
            s.qi,
            e.treasury,
            e.ore
        FROM settlements s
        JOIN settlement_economy e ON e.settlement = s.id
        WHERE s.population >= 180 AND e.treasury >= 25
        ORDER BY e.treasury DESC, s.id LIMIT 6'''
    ).fetchall()
    if len(hosts) < 2:
        return 0

    bidders = db.execute(
        '''SELECT
            s.id,
            s.name,
            s.qi,
            e.treasury
        FROM settlements s
        JOIN settlement_economy e ON e.settlement = s.id
        WHERE s.population >= 80 AND e.treasury >= 35
        ORDER BY e.treasury DESC, s.id LIMIT 12'''
    ).fetchall()
    if len(bidders) < 2:
        return 0

    created = 0
    for host_id, host_name, host_qi, host_treasury, host_ore in hosts[:3]:
        if rng.random() > 0.55:
            continue
        lot_kind, lot_base_title, base_reserve = LOT_KINDS[(year + host_id) % len(LOT_KINDS)]
        if lot_kind == 'rare_ore' and host_ore < 4:
            lot_kind, lot_base_title, base_reserve = LOT_KINDS[3]
        reserve = max(15, base_reserve + (host_qi // 4))
        org_row = db.execute(
            '''SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1''',
            (host_id,),
        ).fetchone()
        host_org = org_row[0] if org_row else None
        lot_title = f'{host_name} {lot_base_title}'

        eligible = [(bid, bname, bqi, btreas)
                    for bid, bname, bqi, btreas in bidders if bid != host_id and btreas >= reserve]
        if not eligible:
            ev = record(db, year, 'auction_unsold', None,
                        f'auction in {host_name} for {lot_title} closed unsold (reserve {reserve})')
            db.execute(
                '''INSERT INTO auctions
                (year,settlement,host_org,lot_kind,lot_title,reserve_price,winning_bid,
                 winner_settlement,escrow_held,house_fee,status,event)
                VALUES(?,?,?,?,?,?,NULL,NULL,0,0,'unsold',?)''',
                (year, host_id, host_org, lot_kind, lot_title, reserve, ev),
            )
            created += 1
            continue

        # Deterministic English-style ascending bid rounds bounded by bidder treasury
        bid_log = []
        high_bid = reserve - 1
        high_bidder = None
        for round_no in range(1, 5):
            round_improved = False
            for bid_id, _bname, bqi, btreas in eligible[:5]:
                max_willing = min(btreas // 2, reserve + 12 + (bqi // 3) + rng.randint(0, 18))
                next_offer = max(reserve, high_bid + max(2, reserve // 10))
                if next_offer <= max_willing and next_offer <= btreas and bid_id != high_bidder:
                    high_bid = next_offer
                    high_bidder = bid_id
                    bid_log.append((bid_id, round_no, next_offer, 1))
                    round_improved = True
                else:
                    bid_log.append((bid_id, round_no, next_offer, 0))
            if not round_improved:
                break

        if high_bidder is None or high_bid < reserve:
            ev = record(db, year, 'auction_unsold', None,
                        f'auction in {host_name} for {lot_title} received no qualifying bid above {reserve}')
            cur = db.execute(
                '''INSERT INTO auctions
                (year,settlement,host_org,lot_kind,lot_title,reserve_price,winning_bid,
                 winner_settlement,escrow_held,house_fee,status,event)
                VALUES(?,?,?,?,?,?,NULL,NULL,0,0,'unsold',?)''',
                (year, host_id, host_org, lot_kind, lot_title, reserve, ev),
            )
            aid = cur.lastrowid
            for bid_id, rno, amt, acc in bid_log:
                db.execute(
                    'INSERT INTO auction_bids(auction,bidder_settlement,round_no,amount,accepted) VALUES(?,?,?,?,?)',
                    (aid, bid_id, rno, amt, acc),
                )
            created += 1
            continue

        # Escrow verification & atomic treasury transfer (house fee 10% retained by host)
        buyer_row = db.execute(
            'SELECT treasury FROM settlement_economy WHERE settlement=?', (high_bidder,)).fetchone()
        if not buyer_row or buyer_row[0] < high_bid:
            continue
        fee = max(1, high_bid // 10)
        db.execute('UPDATE settlement_economy SET treasury = treasury - ? WHERE settlement=?',
                   (high_bid, high_bidder))
        db.execute(
            'UPDATE settlement_economy SET treasury = treasury + ? WHERE settlement=?', (high_bid, host_id))
        if lot_kind == 'rare_ore':
            db.execute('UPDATE settlement_economy SET ore = MAX(0, ore - 2) WHERE settlement=?', (host_id,))
            db.execute('UPDATE settlement_economy SET ore = ore + 2 WHERE settlement=?', (high_bidder,))
        buyer_name = db.execute('SELECT name FROM settlements WHERE id=?',
                                (high_bidder,)).fetchone()[0]
        ev = record(db, year, 'auction_settled', None,
                    f'{buyer_name} won {lot_title} at auction for {high_bid} coin (fee {fee})')
        cur = db.execute(
            '''INSERT INTO auctions
            (year,settlement,host_org,lot_kind,lot_title,reserve_price,winning_bid,
             winner_settlement,escrow_held,house_fee,status,event)
            VALUES(?,?,?,?,?,?,?,?,?,?,'settled',?)''',
            (year, host_id, host_org, lot_kind, lot_title,
             reserve, high_bid, high_bidder, high_bid, fee, ev),
        )
        aid = cur.lastrowid
        for bid_id, rno, amt, acc in bid_log:
            db.execute(
                'INSERT INTO auction_bids(auction,bidder_settlement,round_no,amount,accepted) VALUES(?,?,?,?,?)',
                (aid, bid_id, rno, amt, acc),
            )
        created += 1
    return created


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for aid, yr, host, kind, title, res, win, wname, fee, status in page_rows(
        db,
        '''SELECT a.id, a.year, s.name, a.lot_kind, a.lot_title, a.reserve_price,
                  a.winning_bid, w.name, a.house_fee, a.status
        FROM auctions a
        JOIN settlements s ON s.id = a.settlement
        LEFT JOIN settlements w ON w.id = a.winner_settlement
        ORDER BY a.year DESC, a.id DESC''',
        (),
        page,
    ):
        if status == 'settled':
            print(f'  #{aid} year {yr} | {title} ({kind}) | {win} coin to {wname} (reserve {res}, fee {fee})')
        else:
            print(f'  #{aid} year {yr} | {title} ({kind}) | {status} (reserve {res})')


def inspect_site(db, site_id, page=1):
    """Inspect site.

    Parameters: db, site_id, page.
    """
    for aid, yr, kind, title, res, win, wname, status in page_rows(
        db,
        '''SELECT a.id, a.year, a.lot_kind, a.lot_title, a.reserve_price,
                  a.winning_bid, w.name, a.status
        FROM auctions a
        LEFT JOIN settlements w ON w.id = a.winner_settlement
        WHERE a.settlement=? OR a.winner_settlement=?
        ORDER BY a.year DESC, a.id DESC''',
        (site_id, site_id),
        page,
    ):
        detail = f'{win} coin ({wname})' if status == 'settled' else f'{status} (reserve {res})'
        print(f'  #{aid} year {yr} | {title} [{kind}] — {detail}')
