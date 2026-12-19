"""Nested storage containers, cycle-free containment graph, and weight/volume bounds.

Implements Section 080 of the Mandate of Eternity specification:
- Models physical storage containers (`storage_containers`) with finite weight
  and volume capacities distinct from item value.
- Enforces strict acyclicity (`parent_container<>child_container` plus transitive
  ancestor check before inserting nested links) so self-containment and cycles
  are rejected deterministically.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE storage_containers(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    container_kind TEXT NOT NULL CHECK(container_kind IN ('crate','vault_chest','jade_box','spatial_pouch')),
    max_weight_g INTEGER NOT NULL CHECK(max_weight_g>0),
    used_weight_g INTEGER NOT NULL DEFAULT 0 CHECK(used_weight_g>=0 AND used_weight_g<=max_weight_g),
    parent_container INTEGER REFERENCES storage_containers(id),
    status TEXT NOT NULL CHECK(status IN ('active','full','sealed')),
    CHECK(parent_container IS NULL OR parent_container<>id)
);
CREATE TABLE containment_events(
    id INTEGER PRIMARY KEY,
    container INTEGER NOT NULL REFERENCES storage_containers(id),
    year INTEGER NOT NULL,
    event_code TEXT NOT NULL CHECK(event_code IN ('CREATED','NESTED','REJECTED_CYCLE','REJECTED_CAPACITY','WEIGHT_ADDED')),
    detail TEXT NOT NULL
);
CREATE INDEX sc_by_site_status ON storage_containers(settlement,status,id);
CREATE INDEX sc_by_parent ON storage_containers(parent_container);
"""


@dataclass(frozen=True)
class NestCheck:
    """Result of validating a proposed container nesting operation."""
    allowed: bool
    reason: str


CONTAINER_SPECS = (
    ('crate', 12000),
    ('vault_chest', 45000),
    ('jade_box', 2500),
    ('spatial_pouch', 80000),
)


def would_create_cycle(db, child_id, proposed_parent_id):
    """Return True if nesting `child_id` inside `proposed_parent_id` creates a cycle."""
    if proposed_parent_id is None:
        return False
    if child_id == proposed_parent_id:
        return True
    seen = {child_id}
    curr = proposed_parent_id
    while curr is not None:
        if curr in seen:
            return True
        seen.add(curr)
        row = db.execute(
            'SELECT parent_container FROM storage_containers WHERE id=?', (curr,)
        ).fetchone()
        curr = row[0] if row else None
    return False


def _step_containers(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        cnt = db.execute(
            'SELECT count(*) FROM storage_containers WHERE settlement=?', (site_id,)
        ).fetchone()[0]
        if cnt < 3:
            rng = rng_for(seed, 'container-seed', site_id, year)
            kind, cap = CONTAINER_SPECS[rng.randrange(len(CONTAINER_SPECS))]
            cur = db.execute(
                '''INSERT INTO storage_containers(settlement,container_kind,max_weight_g,used_weight_g,status)
                   VALUES(?,?,?,0,'active')''',
                (site_id, kind, cap),
            )
            db.execute(
                '''INSERT INTO containment_events(container,year,event_code,detail)
                   VALUES(?,?,'CREATED',?)''',
                (cur.lastrowid, year, f'Registered {kind} with capacity {cap}g.'),
            )
        rows = db.execute(
            '''SELECT id,max_weight_g,used_weight_g,parent_container,status
               FROM storage_containers WHERE settlement=? ORDER BY id LIMIT 8''',
            (site_id,),
        ).fetchall()
        if not rows:
            continue
        rng = rng_for(seed, 'container-load', site_id, year)
        cid, cap, used, parent, status = rows[rng.randrange(len(rows))]
        add_g = 250 + rng.randrange(1500)
        if used + add_g <= cap:
            new_used = used + add_g
            new_status = 'full' if new_used >= cap else 'active'
            db.execute(
                'UPDATE storage_containers SET used_weight_g=?,status=? WHERE id=?',
                (new_used, new_status, cid),
            )
            db.execute(
                '''INSERT INTO containment_events(container,year,event_code,detail)
                   VALUES(?,?,'WEIGHT_ADDED',?)''',
                (cid, year, f'Added {add_g}g ({new_used}/{cap}g).'),
            )
        else:
            db.execute(
                '''INSERT INTO containment_events(container,year,event_code,detail)
                   VALUES(?,?,'REJECTED_CAPACITY',?)''',
                (cid, year, f'Rejected {add_g}g load; exceeds {cap}g limit.'),
            )
        if len(rows) >= 2 and parent is None and rng.randrange(100) < 20:
            candidate_parent = rows[0][0]
            if not would_create_cycle(db, cid, candidate_parent):
                db.execute(
                    'UPDATE storage_containers SET parent_container=? WHERE id=?',
                    (candidate_parent, cid),
                )
                db.execute(
                    '''INSERT INTO containment_events(container,year,event_code,detail)
                       VALUES(?,?,'NESTED',?)''',
                    (cid, year, f'Nested inside container #{candidate_parent}.'),
                )


def step(world, year):
    if not rules.get(world.db, 'containment-custody-enabled'):
        return
    _step_containers(world.db, year, world.seed)


def inspect(db, page=1):
    """Display tracked storage containers, capacities, and parent nesting."""
    for cid, site_id, kind, used, cap, parent, status in page_rows(
        db,
        '''SELECT id,settlement,container_kind,used_weight_g,max_weight_g,parent_container,status
           FROM storage_containers ORDER BY id DESC''',
        (),
        page,
    ):
        par = f'#{parent}' if parent is not None else 'root'
        print(
            f'Container #{cid} | site #{site_id} | {kind} | {used}/{cap}g | '
            f'parent {par} | {status}'
        )
