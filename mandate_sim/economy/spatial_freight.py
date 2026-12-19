"""Finite-capacity spatial freight corridors, anchor upkeep, and outage tracking.

Implements Sections 022, 058, and 106 of the Mandate of Eternity specification:
- Models point-to-point `spatial_corridors` linking distinct settlements with
  explicit stability, annual capacity, upkeep cost, and outage state.
- Debits maintenance upkeep strictly from origin `settlement_economy.treasury`;
  degrades and disables unmaintained corridors, feeding `failure_propagation.py`
  (`'SPATIAL_OUTAGE'`).
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE spatial_corridors(
    id INTEGER PRIMARY KEY,
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    dest_site INTEGER NOT NULL REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    capacity_units INTEGER NOT NULL CHECK(capacity_units>0),
    used_units INTEGER NOT NULL DEFAULT 0 CHECK(used_units>=0 AND used_units<=capacity_units),
    stability INTEGER NOT NULL CHECK(stability BETWEEN 0 AND 100),
    upkeep_cost INTEGER NOT NULL CHECK(upkeep_cost>0),
    status TEXT NOT NULL CHECK(status IN ('active','degraded','offline')),
    CHECK(origin_site<>dest_site)
);
CREATE TABLE spatial_dispatches(
    id INTEGER PRIMARY KEY,
    corridor INTEGER NOT NULL REFERENCES spatial_corridors(id),
    year INTEGER NOT NULL,
    units INTEGER NOT NULL CHECK(units>0),
    outcome TEXT NOT NULL CHECK(outcome IN ('delivered','delayed','blocked'))
);
CREATE INDEX spc_by_status ON spatial_corridors(status,stability);
CREATE INDEX spd_by_corridor ON spatial_dispatches(corridor,year DESC,id DESC);
"""


@dataclass(frozen=True)
class CorridorState:
    """Compact status snapshot for spatial logistics capacity."""
    stability: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seed_corridors(db, year, seed):
    existing = db.execute('SELECT count(*) FROM spatial_corridors').fetchone()[0]
    if existing >= 3:
        return
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 8').fetchall()]
    if len(sites) < 2:
        return
    for i in range(len(sites) - 1):
        a, b = sites[i], sites[i + 1]
        exists = db.execute(
            'SELECT 1 FROM spatial_corridors WHERE origin_site=? AND dest_site=? LIMIT 1',
            (a, b),
        ).fetchone()
        if exists:
            continue
        rng = rng_for(seed, 'spatial-seed', a, b, year)
        cap = 6 + rng.randrange(7)
        upkeep = 2 + rng.randrange(4)
        db.execute(
            '''INSERT INTO spatial_corridors
               (origin_site,dest_site,opened_year,capacity_units,used_units,stability,upkeep_cost,status)
               VALUES(?,?,?,?,0,82,?,'active')''',
            (a, b, year, cap, upkeep),
        )
        if db.execute('SELECT count(*) FROM spatial_corridors').fetchone()[0] >= 3:
            break


def _step_corridors(db, year, seed):
    rows = db.execute(
        '''SELECT id,origin_site,capacity_units,stability,upkeep_cost,status
           FROM spatial_corridors ORDER BY id LIMIT 24'''
    ).fetchall()
    has_se = _has_table(db, 'settlement_economy')
    for cid, origin, cap, stab, upkeep, status in rows:
        paid = False
        if has_se:
            paid = bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                    (upkeep, origin, upkeep + 4),
                ).rowcount
            )
        if paid:
            new_stab = min(100, stab + 4)
        else:
            new_stab = max(0, stab - 9)
        if new_stab >= 60:
            new_status = 'active'
        elif new_stab >= 25:
            new_status = 'degraded'
        else:
            new_status = 'offline'
        rng = rng_for(seed, 'spatial-dispatch', cid, year)
        units = 1 + rng.randrange(max(1, cap // 2))
        if new_status == 'offline':
            outcome = 'blocked'
            used = 0
        elif new_status == 'degraded':
            outcome = 'delayed'
            used = min(cap, units)
        else:
            outcome = 'delivered'
            used = min(cap, units)
        db.execute(
            '''UPDATE spatial_corridors
               SET used_units=?,stability=?,status=? WHERE id=?''',
            (used, new_stab, new_status, cid),
        )
        db.execute(
            '''INSERT INTO spatial_dispatches(corridor,year,units,outcome)
               VALUES(?,?,?,?)''',
            (cid, year, units, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'spatial-freight-enabled'):
        return
    _seed_corridors(world.db, year, world.seed)
    _step_corridors(world.db, year, world.seed)


def inspect(db, page=1):
    """Display spatial freight corridors, stability, capacity, and outages."""
    for cid, orig, dest, used, cap, stab, upkeep, status in page_rows(
        db,
        '''SELECT id,origin_site,dest_site,used_units,capacity_units,stability,upkeep_cost,status
           FROM spatial_corridors ORDER BY status='offline' DESC,id''',
        (),
        page,
    ):
        print(
            f'Corridor #{cid} | #{orig}->#{dest} | {used}/{cap} units | '
            f'stab {stab}/100 | upkeep {upkeep} | {status}'
        )
