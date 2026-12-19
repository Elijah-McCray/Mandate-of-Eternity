"""Maintained overland and river trade routes with climate wear and travel safety.

Implements Sections 008, 027, and 052 of the Mandate of Eternity specification:
- Models explicit `trade_routes` connecting distinct settlements with
  terrain class, travel days, safety index, and road condition.
- Applies weather wear from `climate_year_states` (`monsoon`/`frost`) and
  debits annual upkeep strictly from origin `settlement_economy.treasury`.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE trade_routes(
    id INTEGER PRIMARY KEY,
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    dest_site INTEGER NOT NULL REFERENCES settlements(id),
    terrain_kind TEXT NOT NULL CHECK(terrain_kind IN ('valley_road','river_way','mountain_pass','marsh_causeway')),
    travel_days INTEGER NOT NULL CHECK(travel_days BETWEEN 1 AND 30),
    condition_pct INTEGER NOT NULL CHECK(condition_pct BETWEEN 0 AND 100),
    safety_pct INTEGER NOT NULL CHECK(safety_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('open','hazardous','closed')),
    updated_year INTEGER NOT NULL,
    UNIQUE(origin_site,dest_site),
    CHECK(origin_site<>dest_site)
);
CREATE INDEX tr_by_status ON trade_routes(status,condition_pct);
"""

TERRAINS = (
    ('valley_road', 4),
    ('river_way', 3),
    ('mountain_pass', 9),
    ('marsh_causeway', 7),
)


@dataclass(frozen=True)
class RouteState:
    """Compact summary of a route's current condition and status."""
    condition_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seed_routes(db, year, seed):
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 8').fetchall()]
    if len(sites) < 2:
        return
    for i in range(len(sites) - 1):
        a, b = sites[i], sites[i + 1]
        rng = rng_for(seed, 'route-seed', a, b)
        terrain, days = TERRAINS[rng.randrange(len(TERRAINS))]
        db.execute(
            '''INSERT OR IGNORE INTO trade_routes
               (origin_site,dest_site,terrain_kind,travel_days,condition_pct,safety_pct,status,updated_year)
               VALUES(?,?,?,?,85,80,'open',?)''',
            (a, b, terrain, days, year),
        )


def _step_routes(db, year, seed):
    rows = db.execute(
        '''SELECT id,origin_site,condition_pct,safety_pct FROM trade_routes ORDER BY id LIMIT 24'''
    ).fetchall()
    has_se = _has_table(db, 'settlement_economy')
    has_clim = _has_table(db, 'climate_year_states')
    for rid, orig, cond, safe in rows:
        wear = 2
        if has_clim:
            crow = db.execute(
                '''SELECT regime FROM climate_year_states
                   WHERE settlement=? AND year=? AND regime IN ('monsoon','frost')''',
                (orig, year),
            ).fetchone()
            if crow:
                wear = 8
        paid = False
        if has_se:
            paid = bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=6',
                    (orig,),
                ).rowcount
            )
        rng = rng_for(seed, 'route-step', rid, year)
        new_cond = max(0, min(100, cond - wear + (6 if paid else 0)))
        new_safe = max(0, min(100, safe + (rng.randrange(7) - 3)))
        if new_cond >= 55:
            status = 'open'
        elif new_cond >= 20:
            status = 'hazardous'
        else:
            status = 'closed'
        db.execute(
            '''UPDATE trade_routes
               SET condition_pct=?,safety_pct=?,status=?,updated_year=? WHERE id=?''',
            (new_cond, new_safe, status, year, rid),
        )


def step(world, year):
    if not rules.get(world.db, 'trade-routes-enabled'):
        return
    _seed_routes(world.db, year, world.seed)
    _step_routes(world.db, year, world.seed)


def inspect(db, page=1):
    """Display maintained trade routes, condition, safety, and status."""
    for rid, orig, dest, terrain, days, cond, safe, status in page_rows(
        db,
        '''SELECT id,origin_site,dest_site,terrain_kind,travel_days,condition_pct,safety_pct,status
           FROM trade_routes ORDER BY status='closed' DESC,id''',
        (),
        page,
    ):
        print(
            f'Route #{rid} | #{orig}->#{dest} | {terrain} ({days}d) | '
            f'cond {cond}% safe {safe}% | {status}'
        )
