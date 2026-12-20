"""Spatial relay logistics projection and historical abstract dispatches.

Implements Section 106 of the Mandate of Eternity specification:
- Projects actual freight manifests and their resolution into the established
  observer dispatch ledger. Old unlinked records retain their history.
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

MANIFEST_PROJECTION_SCHEMA = """
CREATE TABLE logistics_manifest_links(
    dispatch INTEGER PRIMARY KEY REFERENCES logistics_dispatches(id),
    manifest INTEGER UNIQUE NOT NULL REFERENCES freight_manifests(id)
);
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
    """Mirror real freight results; do not generate another cargo or risk roll."""
    rows=db.execute('''SELECT f.id,f.origin_site,f.dest_site,f.cargo_kind,f.quantity,f.dispatched_year,
        f.eta_year,f.resolved_year,f.delay_penalty,f.status,f.delivered_qty,l.dispatch
        FROM freight_manifests f LEFT JOIN logistics_manifest_links l ON l.manifest=f.id
        WHERE (l.dispatch IS NULL AND (f.dispatched_year=? OR f.status IN ('in_transit','delayed')))
           OR (l.dispatch IS NOT NULL AND EXISTS(SELECT 1 FROM logistics_dispatches d WHERE d.id=l.dispatch AND d.status IN ('in_transit','delayed')))
        ORDER BY f.id''',(year,)).fetchall()
    for manifest,src,dst,mat,qty,dispatched,eta,resolved,delay,status,delivered,dispatch in rows:
        projection=('delivered' if delivered else 'lost') if status=='partial_loss' else status
        delivery_year=resolved if projection=='delivered' else None
        if dispatch is None:
            dispatch=db.execute('''INSERT INTO logistics_dispatches(from_site,to_site,material,quantity,dispatched_year,
                eta_year,delivered_year,delay_penalty,status) VALUES(?,?,?,?,?,?,?,?,?)''',
                (src,dst,mat,qty,dispatched,eta,delivery_year,delay,projection)).lastrowid
            db.execute('INSERT INTO logistics_manifest_links VALUES(?,?)',(dispatch,manifest))
        else:
            db.execute('UPDATE logistics_dispatches SET eta_year=?,delivered_year=?,delay_penalty=?,status=? WHERE id=?',
                       (eta,delivery_year,delay,projection,dispatch))

    settle_legacy_dispatches(db,year,seed)


def settle_legacy_dispatches(db,year,seed):
    """Drain old observer-only dispatches without creating or moving stock."""

    pending = db.execute(
        '''SELECT id,from_site,to_site,eta_year,delay_penalty
           FROM logistics_dispatches d WHERE status IN ('in_transit','delayed')
             AND NOT EXISTS(SELECT 1 FROM logistics_manifest_links l WHERE l.dispatch=d.id) ORDER BY id'''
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
        # Existing projections need to remain accurate even while new views
        # are disabled; actual freight and cash settlement are independent.
        world.db.execute('''UPDATE logistics_dispatches SET eta_year=f.eta_year, delay_penalty=f.delay_penalty,
            delivered_year=CASE WHEN f.delivered_qty>0 THEN f.resolved_year END,
            status=CASE WHEN f.status='partial_loss' THEN CASE WHEN f.delivered_qty>0 THEN 'delivered' ELSE 'lost' END ELSE f.status END
            FROM logistics_manifest_links l JOIN freight_manifests f ON f.id=l.manifest
            WHERE logistics_dispatches.id=l.dispatch AND logistics_dispatches.status IN ('in_transit','delayed')''')
        settle_legacy_dispatches(world.db,year,world.seed)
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
