"""Spatial relay logistics, freight capacity, delays, and delivery receipts.

Implements Section 106 of the Mandate of Eternity specification:
- Tracks scheduled inter-settlement freight dispatches seeded from
  `market_clearings`, measuring transit delays and route congestion.
- Uses `toll_bridges` condition and `river_flood_events` crests to compute
  realistic delay penalties and loss/arrival outcomes.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE logistics_dispatches(
    id INTEGER PRIMARY KEY,
    from_site INTEGER NOT NULL REFERENCES settlements(id),
    to_site INTEGER NOT NULL REFERENCES settlements(id),
    material TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity>0),
    dispatched_year INTEGER NOT NULL,
    eta_year INTEGER NOT NULL,
    delivered_year INTEGER,
    delay_penalty INTEGER NOT NULL DEFAULT 0 CHECK(delay_penalty>=0),
    status TEXT NOT NULL CHECK(status IN ('in_transit','delivered','delayed','lost')),
    CHECK(from_site<>to_site)
);
CREATE INDEX log_disp_by_status ON logistics_dispatches(status,eta_year,id);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _route_delay(db, a, b, year):
    delay = 0
    if _has_table(db, 'toll_bridges'):
        lo, hi = (a, b) if a < b else (b, a)
        row = db.execute(
            'SELECT status,condition FROM toll_bridges WHERE first_site=? AND second_site=?',
            (lo, hi),
        ).fetchone()
        if row and row[0] in ('restricted', 'closed'):
            delay += 1
    if _has_table(db, 'river_flood_events'):
        row = db.execute(
            '''SELECT max(crest_level) FROM river_flood_events
               WHERE year=? AND settlement IN (?,?) AND outcome IN ('overtopped','breached')''',
            (year, a, b),
        ).fetchone()
        if row and row[0] is not None:
            delay += 1
    return delay


def step_logistics(db, year, seed):
    """Spawn freight dispatches from market clearings and settle in-transit deliveries."""
    if _has_table(db, 'market_clearings'):
        trades = db.execute(
            '''SELECT id,seller_site,buyer_site,material,quantity
               FROM market_clearings WHERE year=? ORDER BY id LIMIT 10''',
            (year,),
        ).fetchall()
        for tid, src, dst, mat, qty in trades:
            delay = _route_delay(db, src, dst, year)
            db.execute(
                '''INSERT INTO logistics_dispatches
                   (from_site,to_site,material,quantity,dispatched_year,eta_year,
                    delay_penalty,status)
                   VALUES(?,?,?,?,?,?,?,'in_transit')''',
                (src, dst, mat, qty, year, year + 1 + delay, delay),
            )

    pending = db.execute(
        '''SELECT id,from_site,to_site,eta_year,delay_penalty
           FROM logistics_dispatches WHERE status IN ('in_transit','delayed') ORDER BY id'''
    ).fetchall()
    for did, src, dst, eta, delay in pending:
        rng = rng_for(seed, 'log-disp', did, year)
        if year < eta:
            continue
        if rng.randrange(100) < (4 + delay * 6):
            db.execute(
                "UPDATE logistics_dispatches SET status='lost' WHERE id=?", (did,)
            )
        elif _route_delay(db, src, dst, year) > 0 and rng.randrange(100) < 35:
            db.execute(
                '''UPDATE logistics_dispatches
                   SET eta_year=?,delay_penalty=delay_penalty+1,status='delayed'
                   WHERE id=?''',
                (year + 1, did),
            )
        else:
            db.execute(
                '''UPDATE logistics_dispatches
                   SET delivered_year=?,status='delivered'
                   WHERE id=?''',
                (year, did),
            )


def step(world, year):
    if not rules.get(world.db, 'relay-logistics-enabled'):
        return
    step_logistics(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for did, src, dst, mat, qty, y0, eta, y1, delay, status in page_rows(
        db,
        '''SELECT id,from_site,to_site,material,quantity,dispatched_year,
                  eta_year,delivered_year,delay_penalty,status
           FROM logistics_dispatches ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'Dispatch #{did} #{src}->#{dst} {mat} x{qty} [{status}] '
            f'| {y0}->eta {eta} (del {y1 or "-"}, +{delay}d)'
        )
