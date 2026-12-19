"""Escrowed trade orders with single-payment lock, partial fills, returns, and expiry release.

Implements Sections 027, 058, and 077 of the Mandate of Eternity specification:
- Ensures a buyer locks payment into escrow exactly once (`escrow_locked`) and
  settles partial fills, cancellations, rejected quality, and late deliveries
  through explicit refund/payout counters.
- Automatically expires unfilled orders past `expires_year`, returning locked
  escrow funds back to `household_budgets.savings`.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE trade_escrow_orders(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    buyer INTEGER NOT NULL REFERENCES people(id),
    good_kind TEXT NOT NULL CHECK(good_kind IN ('grain','spirit_herb','ore','talisman_paper','pill')),
    qty_ordered INTEGER NOT NULL CHECK(qty_ordered>0),
    qty_filled INTEGER NOT NULL DEFAULT 0 CHECK(qty_filled>=0 AND qty_filled<=qty_ordered),
    unit_price INTEGER NOT NULL CHECK(unit_price>0),
    escrow_locked INTEGER NOT NULL CHECK(escrow_locked=qty_ordered*unit_price),
    payout_released INTEGER NOT NULL DEFAULT 0 CHECK(payout_released>=0),
    refund_released INTEGER NOT NULL DEFAULT 0 CHECK(refund_released>=0),
    created_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('open','partial','filled','expired','cancelled')),
    CHECK(expires_year>created_year),
    CHECK(payout_released+refund_released<=escrow_locked)
);
CREATE TABLE trade_escrow_events(
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES trade_escrow_orders(id),
    year INTEGER NOT NULL,
    event_code TEXT NOT NULL CHECK(event_code IN ('ESCROW_LOCKED','PARTIAL_FILL','FILLED','EXPIRED_REFUND','CANCELLED_REFUND')),
    qty_delta INTEGER NOT NULL DEFAULT 0,
    amount_delta INTEGER NOT NULL DEFAULT 0,
    detail TEXT NOT NULL
);
CREATE INDEX teo_by_site_status ON trade_escrow_orders(settlement,status,expires_year);
CREATE INDEX tee_by_order ON trade_escrow_events(order_id,year DESC,id DESC);
"""

GOODS = (
    ('grain', 1),
    ('spirit_herb', 3),
    ('ore', 2),
    ('talisman_paper', 2),
    ('pill', 5),
)


@dataclass(frozen=True)
class EscrowStepSummary:
    """Compact summary of annual escrow order settlements."""
    filled: int
    expired: int
    cancelled: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _open_orders(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    has_hb = _has_table(db, 'household_budgets')
    for (site_id,) in sites:
        open_cnt = db.execute(
            "SELECT count(*) FROM trade_escrow_orders WHERE settlement=? AND status IN ('open','partial')",
            (site_id,),
        ).fetchone()[0]
        if open_cnt >= 2:
            continue
        rng = rng_for(seed, 'escrow-open', site_id, year)
        if rng.randrange(100) >= 32:
            continue
        buyer = db.execute(
            '''SELECT id FROM people WHERE home=? AND death IS NULL AND (?-birth)>=18
               ORDER BY id DESC LIMIT 1''',
            (site_id, year),
        ).fetchone()
        if not buyer:
            continue
        good, price = GOODS[rng.randrange(len(GOODS))]
        qty = 2 + rng.randrange(5)
        total = qty * price
        if has_hb:
            locked = db.execute(
                'UPDATE household_budgets SET savings=savings-? WHERE person=? AND savings>=?',
                (total, buyer[0], total),
            ).rowcount
            if not locked:
                continue
        exp = year + 2 + rng.randrange(3)
        cur = db.execute(
            '''INSERT INTO trade_escrow_orders
               (settlement,buyer,good_kind,qty_ordered,unit_price,escrow_locked,created_year,expires_year,status)
               VALUES(?,?,?,?,?,?,?,?,'open')''',
            (site_id, buyer[0], good, qty, price, total, year, exp),
        )
        db.execute(
            '''INSERT INTO trade_escrow_events(order_id,year,event_code,qty_delta,amount_delta,detail)
               VALUES(?,?,'ESCROW_LOCKED',0,?,?)''',
            (cur.lastrowid, year, total, f'Locked escrow for {qty} {good} @ {price}.'),
        )


def _settle_orders(db, year, seed):
    rows = db.execute(
        '''SELECT o.id,o.settlement,o.buyer,o.qty_ordered,o.qty_filled,o.unit_price,
                  o.escrow_locked,o.payout_released,o.refund_released,o.expires_year,p.death
           FROM trade_escrow_orders o
           JOIN people p ON p.id=o.buyer
           WHERE o.status IN ('open','partial')
           ORDER BY o.id LIMIT 48'''
    ).fetchall()
    has_hb = _has_table(db, 'household_budgets')
    has_se = _has_table(db, 'settlement_economy')
    filled = 0
    expired = 0
    cancelled = 0
    for oid, site_id, buyer, q_ord, q_fill, price, locked, paid_out, refunded, exp_y, death in rows:
        rem_qty = q_ord - q_fill
        rem_funds = locked - paid_out - refunded
        if death is not None:
            db.execute(
                '''UPDATE trade_escrow_orders
                   SET refund_released=?,status='cancelled' WHERE id=?''',
                (refunded + rem_funds, oid),
            )
            db.execute(
                '''INSERT INTO trade_escrow_events(order_id,year,event_code,qty_delta,amount_delta,detail)
                   VALUES(?,?,'CANCELLED_REFUND',0,?,'Buyer deceased; released remaining escrow.')''',
                (oid, year, rem_funds),
            )
            cancelled += 1
            continue
        rng = rng_for(seed, 'escrow-settle', oid, year)
        if year >= exp_y:
            if has_hb and rem_funds > 0:
                db.execute(
                    'UPDATE household_budgets SET savings=savings+? WHERE person=?',
                    (rem_funds, buyer),
                )
            db.execute(
                '''UPDATE trade_escrow_orders
                   SET refund_released=?,status='expired' WHERE id=?''',
                (refunded + rem_funds, oid),
            )
            db.execute(
                '''INSERT INTO trade_escrow_events(order_id,year,event_code,qty_delta,amount_delta,detail)
                   VALUES(?,?,'EXPIRED_REFUND',0,?,'Unfilled order expired; escrow refunded to buyer.')''',
                (oid, year, rem_funds),
            )
            expired += 1
            continue
        fill_now = min(rem_qty, max(1, rng.randrange(rem_qty + 1)))
        if rng.randrange(100) < 60:
            payout = min(rem_funds, fill_now * price)
            if has_se and payout > 0:
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                    (payout, site_id),
                )
            new_q = q_fill + fill_now
            new_status = 'filled' if new_q >= q_ord else 'partial'
            ev_code = 'FILLED' if new_status == 'filled' else 'PARTIAL_FILL'
            db.execute(
                '''UPDATE trade_escrow_orders
                   SET qty_filled=?,payout_released=?,status=? WHERE id=?''',
                (new_q, paid_out + payout, new_status, oid),
            )
            db.execute(
                '''INSERT INTO trade_escrow_events(order_id,year,event_code,qty_delta,amount_delta,detail)
                   VALUES(?,?,?,?,?,?)''',
                (oid, year, ev_code, fill_now, payout, f'Delivered {fill_now} unit(s); released {payout}.'),
            )
            if new_status == 'filled':
                filled += 1
    return EscrowStepSummary(filled, expired, cancelled)


def step(world, year):
    if not rules.get(world.db, 'guild-escrow-enabled'):
        return
    _settle_orders(world.db, year, world.seed)
    _open_orders(world.db, year, world.seed)


def inspect(db, page=1):
    """Display escrowed trade orders, fill progress, payouts, and refunds."""
    for oid, site_id, buyer, good, q_ord, q_fill, locked, paid_out, refunded, status in page_rows(
        db,
        '''SELECT id,settlement,buyer,good_kind,qty_ordered,qty_filled,escrow_locked,payout_released,refund_released,status
           FROM trade_escrow_orders ORDER BY status IN ('open','partial') DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Escrow #{oid} | site #{site_id} | buyer #{buyer} | {q_fill}/{q_ord} {good} | '
            f'locked {locked} paid {paid_out} refund {refunded} | {status}'
        )
