"""Physical courier dispatches traveling over maintained routes with delay and loss logs.

Implements Sections 026, 052, and 106 of the Mandate of Eternity specification:
- Records explicit `courier_dispatches` (`decree`, `ledger`, `letter`, `seal`)
  traveling along `trade_routes` rather than instant omniscient messaging.
- Reflects route condition (`open`, `hazardous`, `closed`) directly in
  `delivered`, `delayed`, and `lost` outcomes.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE courier_dispatches(
    id INTEGER PRIMARY KEY,
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    dest_site INTEGER NOT NULL REFERENCES settlements(id),
    dispatch_kind TEXT NOT NULL CHECK(dispatch_kind IN ('decree','ledger','letter','seal')),
    sent_year INTEGER NOT NULL,
    transit_days INTEGER NOT NULL CHECK(transit_days>=1),
    outcome TEXT NOT NULL CHECK(outcome IN ('delivered','delayed','lost')),
    CHECK(origin_site<>dest_site)
);
CREATE INDEX cd_by_outcome ON courier_dispatches(outcome,sent_year DESC,id DESC);
"""

KINDS = ('decree', 'ledger', 'letter', 'seal')


@dataclass(frozen=True)
class DispatchResult:
    """Compact summary of a physical courier dispatch."""
    transit_days: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_dispatches(db, year, seed):
    if _has_table(db, 'trade_routes'):
        routes = db.execute(
            '''SELECT origin_site,dest_site,travel_days,status
               FROM trade_routes ORDER BY id LIMIT 16'''
        ).fetchall()
    else:
        sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 8').fetchall()]
        routes = [(sites[i], sites[i + 1], 5, 'open') for i in range(max(0, len(sites) - 1))]
    for orig, dest, days, r_status in routes:
        rng = rng_for(seed, 'courier-disp', orig, dest, year)
        if rng.randrange(100) >= 35:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        roll = rng.randrange(100)
        if r_status == 'closed':
            outcome = 'lost' if roll < 45 else 'delayed'
            t_days = days + 6 + rng.randrange(8)
        elif r_status == 'hazardous':
            outcome = 'lost' if roll < 18 else ('delayed' if roll < 58 else 'delivered')
            t_days = days + (rng.randrange(6) if outcome != 'delivered' else 0)
        else:
            outcome = 'delayed' if roll < 14 else 'delivered'
            t_days = days + (1 + rng.randrange(3) if outcome == 'delayed' else 0)
        db.execute(
            '''INSERT INTO courier_dispatches(origin_site,dest_site,dispatch_kind,sent_year,transit_days,outcome)
               VALUES(?,?,?,?,?,?)''',
            (orig, dest, kind, year, t_days, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'courier-dispatches-enabled'):
        return
    _step_dispatches(world.db, year, world.seed)


def inspect(db, page=1):
    """Display physical courier dispatches, transit days, and delivery outcomes."""
    for did, orig, dest, kind, yr, days, outcome in page_rows(
        db,
        '''SELECT id,origin_site,dest_site,dispatch_kind,sent_year,transit_days,outcome
           FROM courier_dispatches ORDER BY sent_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Dispatch #{did} | #{orig}->#{dest} | {kind:6s} yr {yr} | '
            f'{days}d | {outcome}'
        )
