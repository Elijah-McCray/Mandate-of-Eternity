"""Treasury-funded cultural festivals, attendance counts, and cohesion records.

Implements Sections 028, 053, and 105 of the Mandate of Eternity specification:
- Records explicit `cultural_festivals` (`harvest_feast`, `lantern_night`,
  `ancestral_rite`, `market_fair`) funded from `settlement_economy.treasury`.
- Tracks scaled attendance and marks festivals `cancelled_funds` when a
  settlement cannot afford upkeep.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE cultural_festivals(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    festival_kind TEXT NOT NULL CHECK(festival_kind IN ('harvest_feast','lantern_night','ancestral_rite','market_fair')),
    cost_spent INTEGER NOT NULL DEFAULT 0 CHECK(cost_spent>=0),
    attendance INTEGER NOT NULL DEFAULT 0 CHECK(attendance>=0),
    cohesion_gain INTEGER NOT NULL DEFAULT 0 CHECK(cohesion_gain BETWEEN 0 AND 10),
    status TEXT NOT NULL CHECK(status IN ('held','cancelled_funds')),
    UNIQUE(settlement,year,festival_kind)
);
CREATE INDEX cf_by_site_yr ON cultural_festivals(settlement,year DESC);
"""

KINDS = ('harvest_feast', 'lantern_night', 'ancestral_rite', 'market_fair')


@dataclass(frozen=True)
class FestivalOutcome:
    """Compact summary of an annual festival event."""
    status: str
    attendance: int
    cohesion_gain: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_festivals(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    has_se = _has_table(db, 'settlement_economy')
    for (site_id,) in sites:
        rng = rng_for(seed, 'festival-yr', site_id, year)
        if rng.randrange(100) >= 35:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        cost = 2 + rng.randrange(3)
        paid = (not has_se) or bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                (cost, site_id, cost + 4),
            ).rowcount
        )
        if paid:
            res_cnt = db.execute(
                'SELECT count(*) FROM people WHERE home=? AND death IS NULL', (site_id,)
            ).fetchone()[0]
            attendance = max(1, min(res_cnt, 10 + rng.randrange(25))) if res_cnt else 0
            gain = 2 + rng.randrange(5)
            status = 'held'
            spent = cost
        else:
            attendance = 0
            gain = 0
            status = 'cancelled_funds'
            spent = 0
        db.execute(
            '''INSERT OR IGNORE INTO cultural_festivals
               (settlement,year,festival_kind,cost_spent,attendance,cohesion_gain,status)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, year, kind, spent, attendance, gain, status),
        )


def step(world, year):
    if not rules.get(world.db, 'festival-attendance-enabled'):
        return
    _step_festivals(world.db, year, world.seed)


def inspect(db, page=1):
    """Display held and cancelled seasonal cultural festivals."""
    for fid, site_id, yr, kind, cost, att, gain, status in page_rows(
        db,
        '''SELECT id,settlement,year,festival_kind,cost_spent,attendance,cohesion_gain,status
           FROM cultural_festivals ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Festival #{fid} | site #{site_id} yr {yr} | {kind} | '
            f'cost {cost} att {att} +{gain} | {status}'
        )
