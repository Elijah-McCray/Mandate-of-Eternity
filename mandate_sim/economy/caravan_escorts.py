"""Armed caravan escort assignments funded from treasury along maintained trade routes.

Implements Sections 026, 027, and 052 of the Mandate of Eternity specification:
- Records explicit `caravan_escorts` departing along `trade_routes` with wages
  debited strictly from origin `settlement_economy.treasury`.
- Evaluates transit safety from route `safety_pct` and `status`, recording
  `safe`, `skirmish`, or `aborted` outcomes transparently.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE caravan_escorts(
    id INTEGER PRIMARY KEY,
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    dest_site INTEGER NOT NULL REFERENCES settlements(id),
    captain INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    wage_paid INTEGER NOT NULL CHECK(wage_paid>=0),
    route_safety_snapshot INTEGER NOT NULL CHECK(route_safety_snapshot BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('safe','skirmish','aborted')),
    CHECK(origin_site<>dest_site)
);
CREATE INDEX ce_by_year_outcome ON caravan_escorts(year DESC,outcome);
"""


@dataclass(frozen=True)
class EscortOutcome:
    """Compact summary of an armed caravan escort run."""
    wage_paid: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_escorts(db, year, seed):
    if not _has_table(db, 'trade_routes'):
        return
    routes = db.execute(
        '''SELECT origin_site,dest_site,safety_pct,status
           FROM trade_routes ORDER BY id LIMIT 16'''
    ).fetchall()
    has_se = _has_table(db, 'settlement_economy')
    for orig, dest, safety, r_status in routes:
        rng = rng_for(seed, 'escort-run', orig, dest, year)
        if rng.randrange(100) >= 30:
            continue
        captain = db.execute(
            'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY realm DESC,id LIMIT 1',
            (orig,),
        ).fetchone()
        if not captain:
            continue
        wage = 3
        paid = (not has_se) or bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                (wage, orig, wage + 4),
            ).rowcount
        )
        if not paid or r_status == 'closed':
            outcome = 'aborted'
            w_out = 0 if not paid else wage
        else:
            roll = rng.randrange(100)
            outcome = 'safe' if roll < safety else 'skirmish'
            w_out = wage
        db.execute(
            '''INSERT INTO caravan_escorts
               (origin_site,dest_site,captain,year,wage_paid,route_safety_snapshot,outcome)
               VALUES(?,?,?,?,?,?,?)''',
            (orig, dest, captain[0], year, w_out, safety, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'caravan-escorts-enabled'):
        return
    _step_escorts(world.db, year, world.seed)


def inspect(db, page=1):
    """Display armed caravan escort runs and safety outcomes."""
    for eid, orig, dest, cap, yr, wage, safe, outcome in page_rows(
        db,
        '''SELECT id,origin_site,dest_site,captain,year,wage_paid,route_safety_snapshot,outcome
           FROM caravan_escorts ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Escort #{eid} | #{orig}->#{dest} capt #{cap} yr {yr} | '
            f'wage {wage} safe {safe}% | {outcome}'
        )
