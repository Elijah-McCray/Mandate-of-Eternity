"""Sect alchemy commission orders, fulfillment audits, and supply bottlenecks.

Implements Sections 021, 055, and 095 of the Mandate of Eternity specification:
- Logs `alchemy_order_logs` tracking pill quantities ordered vs delivered and
  fulfillment outcome (`fulfilled`, `short_filled`, `cancelled`).
- Responds directly to `pill_audit_logs` tainted findings and
  `herb_curing_logs` spoilage losses.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE alchemy_order_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    commissioner INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    qty_ordered INTEGER NOT NULL CHECK(qty_ordered>=1),
    qty_delivered INTEGER NOT NULL CHECK(qty_delivered>=0),
    status TEXT NOT NULL CHECK(status IN ('fulfilled','short_filled','cancelled'))
);
CREATE INDEX aol_by_site_yr ON alchemy_order_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class AlchemyOrderEntry:
    """Compact summary of a sect alchemy commission order."""
    qty_ordered: int
    qty_delivered: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_orders(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_pill = _has_table(db, 'pill_audit_logs')
    has_herb = _has_table(db, 'herb_curing_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'alchemy-order', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        comm = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not comm:
            continue
        pid = comm[0]
        tainted = bool(
            has_pill
            and db.execute(
                "SELECT 1 FROM pill_audit_logs WHERE settlement=? AND verdict='tainted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        herb_loss = bool(
            has_herb
            and db.execute(
                "SELECT 1 FROM herb_curing_logs WHERE settlement=? AND status IN ('damp_loss','scorched') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        ordered = 6 + rng.randrange(14)
        if tainted:
            delivered = 0
            status = 'cancelled'
        elif herb_loss:
            delivered = max(1, ordered // 2)
            status = 'short_filled'
        else:
            delivered = ordered
            status = 'fulfilled'
        db.execute(
            '''INSERT INTO alchemy_order_logs(settlement,commissioner,year,qty_ordered,qty_delivered,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, ordered, delivered, status),
        )


def step(world, year):
    if not rules.get(world.db, 'alchemy-orders-enabled'):
        return
    _step_orders(world.db, year, world.seed)


def inspect(db, page=1):
    """Display sect alchemy commission orders and fulfillment status."""
    for oid, site_id, pid, yr, qord, qdel, status in page_rows(
        db,
        '''SELECT id,settlement,commissioner,year,qty_ordered,qty_delivered,status
           FROM alchemy_order_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'AlchemyOrder #{oid} | site #{site_id} comm #{pid} yr {yr} | '
            f'{qdel}/{qord} ({status})'
        )
