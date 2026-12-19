"""Deterministic causality log and annual replay-digest ledger.

Implements Sections 004 and 083 of the Mandate of Eternity specification:
- Records durable parent-to-child causal edges between events with bounded depth
- Computes deterministic annual world-state SHA-256 digests from authoritative
  counts (population, settlements, organizations, events) for replay checks
- Flags monotonicity or depth-cap anomalies and exposes paginated inspection
"""

import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


MAX_CASCADE_DEPTH = 12

SCHEMA = """
CREATE TABLE causal_edges(
    id INTEGER PRIMARY KEY,
    year INTEGER NOT NULL,
    parent_event INTEGER REFERENCES events(id),
    child_event INTEGER NOT NULL REFERENCES events(id),
    depth INTEGER NOT NULL DEFAULT 1 CHECK(depth BETWEEN 1 AND 12),
    subsystem TEXT NOT NULL,
    UNIQUE(parent_event,child_event)
);
CREATE TABLE annual_replay_digests(
    year INTEGER PRIMARY KEY,
    living_people INTEGER NOT NULL CHECK(living_people>=0),
    settlements_count INTEGER NOT NULL CHECK(settlements_count>=0),
    organizations_count INTEGER NOT NULL CHECK(organizations_count>=0),
    events_count INTEGER NOT NULL CHECK(events_count>=0),
    max_depth_seen INTEGER NOT NULL DEFAULT 0 CHECK(max_depth_seen BETWEEN 0 AND 12),
    state_digest TEXT NOT NULL,
    monotonic INTEGER NOT NULL DEFAULT 1 CHECK(monotonic IN (0,1))
);
CREATE INDEX causal_edges_by_year ON causal_edges(year DESC,id DESC);
CREATE INDEX causal_edges_by_parent ON causal_edges(parent_event,child_event);
"""


def record_edge(db, year, child_event, subsystem, parent_event=None):
    """Record a bounded causal edge; returns assigned depth."""
    depth = 1
    if parent_event is not None:
        row = db.execute(
            'SELECT depth FROM causal_edges WHERE child_event=? ORDER BY depth DESC LIMIT 1',
            (parent_event,),
        ).fetchone()
        if row:
            depth = min(MAX_CASCADE_DEPTH, row[0] + 1)
    db.execute(
        '''INSERT OR IGNORE INTO causal_edges(year,parent_event,child_event,depth,subsystem)
           VALUES(?,?,?,?,?)''',
        (year, parent_event, child_event, depth, subsystem),
    )
    return depth


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def compute_annual_digest(db, year):
    """Compute a deterministic SHA-256 fingerprint of authoritative world state."""
    living_row = db.execute(
        '''SELECT count(*),coalesce(sum(realm),0),coalesce(sum(progress),0),
                  coalesce(sum(lifespan),0)
           FROM people WHERE death IS NULL'''
    ).fetchone()
    living, sum_realm, sum_prog, sum_life = living_row

    site_row = db.execute(
        '''SELECT count(*),coalesce(sum(population),0),coalesce(sum(food),0),
                  coalesce(sum(qi),0),coalesce(sum(shortage),0)
           FROM settlements'''
    ).fetchone()
    sites, sum_pop, sum_food, sum_qi, sum_short = site_row

    econ_row = db.execute(
        '''SELECT coalesce(sum(treasury),0),coalesce(sum(ore),0),
                  coalesce(sum(tools),0),coalesce(sum(infrastructure),0)
           FROM settlement_economy'''
    ).fetchone()
    sum_treas, sum_ore, sum_tools, sum_infra = econ_row

    orgs = db.execute('SELECT count(*) FROM organizations WHERE dissolved IS NULL').fetchone()[0]
    events = db.execute('SELECT count(*) FROM events WHERE year<=?', (year,)).fetchone()[0]
    max_event_id = db.execute(
        'SELECT coalesce(max(id),0) FROM events WHERE year<=?', (year,)
    ).fetchone()[0]
    max_depth = db.execute(
        'SELECT coalesce(max(depth),0) FROM causal_edges WHERE year=?', (year,)
    ).fetchone()[0]

    prev = db.execute(
        'SELECT year,events_count FROM annual_replay_digests WHERE year<? ORDER BY year DESC LIMIT 1',
        (year,),
    ).fetchone()
    monotonic = 1
    if prev is not None and (year <= prev[0] or events < prev[1]):
        monotonic = 0

    snapshot = {
        'year': year,
        'living': [living, sum_realm, sum_prog, sum_life],
        'sites': [sites, sum_pop, sum_food, sum_qi, sum_short],
        'econ': [sum_treas, sum_ore, sum_tools, sum_infra],
        'orgs': orgs,
        'events': [events, max_event_id, max_depth],
    }
    if _has_table(db, 'material_lots'):
        lot = db.execute(
            'SELECT count(*),coalesce(sum(remaining_qty),0) FROM material_lots'
        ).fetchone()
        snapshot['lots'] = list(lot)
    if _has_table(db, 'household_budgets'):
        hb = db.execute(
            'SELECT count(*),coalesce(sum(savings),0),coalesce(sum(debt),0) FROM household_budgets'
        ).fetchone()
        snapshot['budgets'] = list(hb)
    if _has_table(db, 'tracked_artifacts'):
        ta = db.execute(
            'SELECT count(*),coalesce(sum(integrity),0) FROM tracked_artifacts'
        ).fetchone()
        snapshot['artifacts'] = list(ta)

    digest = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:32]
    return living, sites, orgs, events, max_depth, digest, monotonic


def step_log(db, year):
    """Link any newly recorded events with prior causal roots and store year digest."""
    living, sites, orgs, events, max_depth, digest, monotonic = compute_annual_digest(db, year)
    db.execute(
        '''INSERT INTO annual_replay_digests
           (year,living_people,settlements_count,organizations_count,events_count,
            max_depth_seen,state_digest,monotonic)
           VALUES(?,?,?,?,?,?,?,?)
           ON CONFLICT(year) DO UPDATE SET
             living_people=excluded.living_people,
             settlements_count=excluded.settlements_count,
             organizations_count=excluded.organizations_count,
             events_count=excluded.events_count,
             max_depth_seen=excluded.max_depth_seen,
             state_digest=excluded.state_digest,
             monotonic=excluded.monotonic''',
        (year, living, sites, orgs, events, max_depth, digest, monotonic),
    )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'causality-log-enabled'):
        return
    step_log(world.db, year)


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for yr, living, sites, orgs, events, depth, digest, mono in page_rows(
        db,
        '''SELECT year,living_people,settlements_count,organizations_count,
                  events_count,max_depth_seen,state_digest,monotonic
           FROM annual_replay_digests ORDER BY year DESC''',
        (),
        page,
    ):
        flag = 'ok' if mono else 'NON-MONOTONIC'
        print(
            f'Year {yr} [{flag}] | digest {digest[:12]} | pop {living} sites {sites} '
            f'orgs {orgs} events {events} | depth {depth}'
        )
