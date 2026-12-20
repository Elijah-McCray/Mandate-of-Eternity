"""Staged formation array instances, anchor ownership, replacement logs, and DAG nesting.

Implements Sections 022, 056, and 097 of the Mandate of Eternity specification:
- Tracks explicit `formation_instances` across the full engineering lifecycle
  (`surveyed` -> `designed` -> `permitted` -> `funded` -> `constructed` ->
  `calibrated` -> `active` -> `degraded` -> `offline` -> `decommissioned`).
- Persists physical anchor identities and replacement events (`formation_anchors`).
- Enforces cycle-free nested formation dependencies (`parent_instance<>id` plus
  transitive ancestor check).
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE formation_instances(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    array_kind TEXT NOT NULL CHECK(array_kind IN ('ward','qi_gathering','preservation','signal','boundary')),
    stage TEXT NOT NULL CHECK(stage IN (
        'surveyed','designed','permitted','funded','constructed',
        'calibrated','active','degraded','offline','decommissioned'
    )),
    power_budget INTEGER NOT NULL CHECK(power_budget>0),
    condition_pct INTEGER NOT NULL CHECK(condition_pct BETWEEN 0 AND 100),
    parent_instance INTEGER REFERENCES formation_instances(id),
    created_year INTEGER NOT NULL,
    CHECK(parent_instance IS NULL OR parent_instance<>id)
);
CREATE TABLE formation_anchors(
    id INTEGER PRIMARY KEY,
    instance INTEGER NOT NULL REFERENCES formation_instances(id),
    anchor_kind TEXT NOT NULL CHECK(anchor_kind IN ('flag','plate','core','pillar')),
    installed_year INTEGER NOT NULL,
    replaced_year INTEGER,
    status TEXT NOT NULL CHECK(status IN ('active','worn','replaced'))
);
CREATE INDEX fi_by_site_stage ON formation_instances(settlement,stage,id);
CREATE INDEX fa_by_instance ON formation_anchors(instance,status);
CREATE TABLE formation_components(
    id INTEGER PRIMARY KEY,
    instance INTEGER NOT NULL REFERENCES formation_instances(id),
    component_kind TEXT NOT NULL CHECK(component_kind IN ('flag','plate','core','pillar','controller')),
    material_grade INTEGER NOT NULL CHECK(material_grade BETWEEN 1 AND 100),
    condition_pct INTEGER NOT NULL CHECK(condition_pct BETWEEN 0 AND 100),
    footprint INTEGER NOT NULL CHECK(footprint>0),
    installed_year INTEGER,
    retired_year INTEGER,
    status TEXT NOT NULL CHECK(status IN ('planned','installed','worn','failed','retired')),
    UNIQUE(instance,component_kind)
);
CREATE TABLE formation_work_roles(
    id INTEGER PRIMARY KEY,
    instance INTEGER NOT NULL REFERENCES formation_instances(id),
    person INTEGER NOT NULL REFERENCES people(id),
    role TEXT NOT NULL CHECK(role IN ('geomancer','architect','refiner','inscriber','maintainer')),
    year INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('assigned','unavailable','completed','interrupted')),
    detail TEXT NOT NULL,
    UNIQUE(instance,role,year)
);
CREATE TABLE formation_operation_log(
    id INTEGER PRIMARY KEY,
    instance INTEGER NOT NULL REFERENCES formation_instances(id),
    year INTEGER NOT NULL,
    power_available INTEGER NOT NULL CHECK(power_available>=0),
    power_required INTEGER NOT NULL CHECK(power_required>0),
    active_effect INTEGER NOT NULL CHECK(active_effect>=0),
    result TEXT NOT NULL CHECK(result IN ('operational','underpowered','offline','maintenance')),
    UNIQUE(instance,year)
);
CREATE INDEX fc_by_instance_status ON formation_components(instance,status);
CREATE INDEX fwr_by_person_year ON formation_work_roles(person,year);
CREATE TABLE formation_designs(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    array_kind TEXT NOT NULL CHECK(array_kind IN ('ward','qi_gathering','preservation','signal','boundary')),
    version INTEGER NOT NULL DEFAULT 1 CHECK(version>0),
    allowed_footprint INTEGER NOT NULL CHECK(allowed_footprint>0),
    source_port TEXT NOT NULL CHECK(source_port IN ('ambient_qi','spirit_spring','stored_vessel','manual_charge')),
    base_capacity INTEGER NOT NULL CHECK(base_capacity>0),
    stacking_rule TEXT NOT NULL CHECK(stacking_rule IN ('exclusive','diminishing','compatible')),
    created_year INTEGER NOT NULL,
    UNIQUE(array_kind,version)
);
CREATE TABLE formation_design_nodes(
    id INTEGER PRIMARY KEY,
    design INTEGER NOT NULL REFERENCES formation_designs(id),
    node_key TEXT NOT NULL,
    anchor_kind TEXT NOT NULL CHECK(anchor_kind IN ('flag','plate','core','pillar','controller')),
    required INTEGER NOT NULL CHECK(required IN (0,1)),
    capacity_share INTEGER NOT NULL CHECK(capacity_share BETWEEN 0 AND 100),
    UNIQUE(design,node_key)
);
CREATE TABLE formation_design_links(
    id INTEGER PRIMARY KEY,
    design INTEGER NOT NULL REFERENCES formation_designs(id),
    from_node TEXT NOT NULL,
    to_node TEXT NOT NULL,
    link_kind TEXT NOT NULL CHECK(link_kind IN ('conductive','control','resonant')),
    max_load INTEGER NOT NULL CHECK(max_load>0),
    CHECK(from_node<>to_node),
    UNIQUE(design,from_node,to_node,link_kind)
);
CREATE TABLE formation_instance_designs(
    instance INTEGER PRIMARY KEY REFERENCES formation_instances(id),
    design INTEGER NOT NULL REFERENCES formation_designs(id),
    owner_person INTEGER REFERENCES people(id),
    access_policy TEXT NOT NULL CHECK(access_policy IN ('public','members','owner','licensed')),
    footprint_used INTEGER NOT NULL CHECK(footprint_used>0),
    link_condition_pct INTEGER NOT NULL CHECK(link_condition_pct BETWEEN 0 AND 100),
    assigned_year INTEGER NOT NULL
);
CREATE TABLE formation_service_requests(
    id INTEGER PRIMARY KEY,
    instance INTEGER NOT NULL REFERENCES formation_instances(id),
    requester INTEGER REFERENCES people(id),
    service_kind TEXT NOT NULL CHECK(service_kind IN ('cultivation_slot','research_measurement','travel_signal','preservation')),
    requested_units INTEGER NOT NULL CHECK(requested_units>0),
    priority INTEGER NOT NULL CHECK(priority BETWEEN 1 AND 9),
    requested_year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('queued','allocated','denied','completed')),
    UNIQUE(instance,requester,service_kind,requested_year)
);
CREATE TABLE formation_service_allocations(
    id INTEGER PRIMARY KEY,
    request INTEGER NOT NULL UNIQUE REFERENCES formation_service_requests(id),
    instance INTEGER NOT NULL REFERENCES formation_instances(id),
    year INTEGER NOT NULL,
    allocated_units INTEGER NOT NULL CHECK(allocated_units>=0),
    available_units INTEGER NOT NULL CHECK(available_units>=0),
    rationale TEXT NOT NULL
);
CREATE INDEX fsr_instance_queue ON formation_service_requests(instance,status,priority DESC,requested_year,id);
CREATE INDEX fsa_instance_year ON formation_service_allocations(instance,year);
CREATE TABLE formation_disruptions(
    id INTEGER PRIMARY KEY,
    instance INTEGER NOT NULL REFERENCES formation_instances(id),
    year INTEGER NOT NULL,
    trigger_kind TEXT NOT NULL CHECK(trigger_kind IN ('low_qi','disaster','component_wear','link_fault')),
    severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 100),
    capacity_lost INTEGER NOT NULL CHECK(capacity_lost>=0),
    response TEXT NOT NULL CHECK(response IN ('derated','offline','maintenance_due')),
    UNIQUE(instance,year,trigger_kind)
);
CREATE INDEX fd_instance_year ON formation_disruptions(instance,year DESC);
"""

STAGES = (
    'surveyed', 'designed', 'permitted', 'funded', 'constructed',
    'calibrated', 'active', 'degraded', 'offline', 'decommissioned',
)
ARRAY_KINDS = ('ward', 'qi_gathering', 'preservation', 'signal', 'boundary')
ANCHOR_KINDS = ('flag', 'plate', 'core', 'pillar')
ROLE_BY_STAGE = {
    'surveyed': 'geomancer', 'designed': 'architect', 'permitted': 'architect',
    'funded': 'refiner', 'constructed': 'inscriber', 'calibrated': 'maintainer',
    'degraded': 'maintainer', 'offline': 'maintainer',
}
COMPONENTS_BY_KIND = {
    'ward': ('flag', 'plate', 'core', 'controller'),
    'qi_gathering': ('pillar', 'plate', 'core', 'controller'),
    'preservation': ('plate', 'core', 'controller'),
    'signal': ('flag', 'pillar', 'controller'),
    'boundary': ('flag', 'plate', 'pillar', 'core'),
}
DESIGN_NODES = {
    'ward': (('core', 'core', 1, 45), ('screen', 'flag', 1, 35), ('control', 'controller', 1, 20)),
    'qi_gathering': (('core', 'core', 1, 40), ('pillars', 'pillar', 1, 45), ('control', 'controller', 1, 15)),
    'preservation': (('core', 'core', 1, 50), ('plates', 'plate', 1, 35), ('control', 'controller', 1, 15)),
    'signal': (('mast', 'pillar', 1, 45), ('flags', 'flag', 1, 35), ('control', 'controller', 1, 20)),
    'boundary': (('core', 'core', 1, 35), ('pillars', 'pillar', 1, 45), ('plates', 'plate', 1, 20)),
}


@dataclass(frozen=True)
class FormationHealth:
    """Compact summary of an array's operational state."""
    stage: str
    condition_pct: int


def settlement_retreat_support(db, settlement):
    """Return reliable qi-gathering support available to local retreats.

    The older network model represents civic-scale arrays while this model
    represents named, staged installations.  Retreats may benefit from both,
    but an unfinished, degraded, or offline installation must never grant a
    silent bonus merely because it was once funded.
    """
    row = db.execute(
        '''SELECT count(*),coalesce(max(condition_pct),0)
           FROM formation_instances
           WHERE settlement=? AND array_kind='qi_gathering'
             AND stage='active' AND condition_pct>=60''',
        (settlement,),
    ).fetchone()
    if not row or not row[0]:
        return 0
    return min(2, row[0]) + int(row[1] >= 85)


def settlement_ward_support(db, settlement):
    """Return the current defensive contribution of active ward arrays."""
    row = db.execute(
        '''SELECT count(*),coalesce(avg(condition_pct),0)
           FROM formation_instances
           WHERE settlement=? AND array_kind='ward'
             AND stage='active' AND condition_pct>=45''',
        (settlement,),
    ).fetchone()
    if not row or not row[0]:
        return 0
    return min(12, row[0] * 3 + int((row[1] or 0) // 25))


def would_create_cycle(db, child_id, proposed_parent_id):
    """Reject self-nesting or cyclic nested formation dependencies."""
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
            'SELECT parent_instance FROM formation_instances WHERE id=?', (curr,)
        ).fetchone()
        curr = row[0] if row else None
    return False


def _ensure_components(db, instance, kind, year, seed):
    """Create the physical bill of components once, retaining every item."""
    rng = rng_for(seed, 'formation-components', instance)
    for component in COMPONENTS_BY_KIND[kind]:
        db.execute(
            '''INSERT OR IGNORE INTO formation_components
               (instance,component_kind,material_grade,condition_pct,footprint,status)
               VALUES(?,?,?,?,?,'planned')''',
            (instance, component, 35 + rng.randrange(51), 100,
             1 + rng.randrange(3)),
        )


def _ensure_design(db, kind, year):
    """Compile a small, inspectable topology instead of treating a name as a design."""
    row = db.execute('SELECT id FROM formation_designs WHERE array_kind=? AND version=1', (kind,)).fetchone()
    if row:
        return row[0]
    source = 'ambient_qi' if kind in ('ward', 'qi_gathering', 'boundary') else 'manual_charge'
    capacity = {'ward': 8, 'qi_gathering': 6, 'preservation': 7, 'signal': 5, 'boundary': 9}[kind]
    stacking = 'exclusive' if kind == 'boundary' else ('diminishing' if kind == 'qi_gathering' else 'compatible')
    cur = db.execute(
        '''INSERT INTO formation_designs(name,array_kind,allowed_footprint,source_port,base_capacity,stacking_rule,created_year)
           VALUES(?,?,?,?,?,?,?)''',
        (f'{kind.replace("_", " ").title()} standard array', kind, len(DESIGN_NODES[kind]) * 3,
         source, capacity, stacking, year),
    )
    design = cur.lastrowid
    nodes = DESIGN_NODES[kind]
    for key, anchor, required, share in nodes:
        db.execute('''INSERT INTO formation_design_nodes(design,node_key,anchor_kind,required,capacity_share)
                       VALUES(?,?,?,?,?)''', (design, key, anchor, required, share))
    for (left, *_), (right, *__) in zip(nodes, nodes[1:]):
        db.execute('''INSERT INTO formation_design_links(design,from_node,to_node,link_kind,max_load)
                       VALUES(?,?,?,'conductive',?)''', (design, left, right, capacity))
    return design


def _assign_design(db, instance, kind, site, year):
    if db.execute('SELECT 1 FROM formation_instance_designs WHERE instance=?', (instance,)).fetchone():
        return
    design = _ensure_design(db, kind, year)
    owner = db.execute('SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY comprehension DESC,id LIMIT 1', (site,)).fetchone()
    footprint = db.execute('SELECT coalesce(sum(footprint),1) FROM formation_components WHERE instance=?', (instance,)).fetchone()[0]
    db.execute('''INSERT INTO formation_instance_designs(instance,design,owner_person,access_policy,footprint_used,link_condition_pct,assigned_year)
                   VALUES(?,?,?,'public',?,?,?)''', (instance, design, owner[0] if owner else None, footprint, 100, year))


def _allocate_services(db, instance, year, available, stage):
    """Allocate a finite annual output; queued requests never receive phantom full service."""
    if stage != 'active' or available <= 0:
        db.execute("UPDATE formation_service_requests SET status='denied' WHERE instance=? AND requested_year=? AND status='queued'", (instance, year))
        return
    remaining = available
    requests = db.execute('''SELECT id,requested_units,service_kind FROM formation_service_requests
                             WHERE instance=? AND requested_year=? AND status='queued'
                             ORDER BY priority DESC,id''', (instance, year)).fetchall()
    for rid, wanted, service in requests:
        grant = min(remaining, wanted)
        rationale = 'capacity allocated by recorded priority' if grant else 'capacity exhausted by earlier requests'
        db.execute('''INSERT OR REPLACE INTO formation_service_allocations
                       (request,instance,year,allocated_units,available_units,rationale) VALUES(?,?,?,?,?,?)''',
                   (rid, instance, year, grant, available, rationale))
        db.execute('UPDATE formation_service_requests SET status=? WHERE id=?', ('allocated' if grant else 'denied', rid))
        remaining -= grant
    # A small automatic public request makes active civic arrays observable while staying capacity-bounded.
    if not requests and available:
        db.execute('''INSERT OR IGNORE INTO formation_service_requests(instance,requester,service_kind,requested_units,priority,requested_year,status)
                      VALUES(?,NULL,'cultivation_slot',1,1,?,'queued')''', (instance, year))


def request_service(db, instance, requester, service_kind, units, year, priority=1):
    """Queue a lawful, finite array service request for the current interval.

    This API deliberately accepts an identified requester (or a public NULL
    request), checks the recorded access policy, and records denial rather
    than granting an implicit region-wide bonus.
    """
    if service_kind not in ('cultivation_slot', 'research_measurement', 'travel_signal', 'preservation'):
        raise ValueError('unknown formation service')
    if units <= 0 or not 1 <= priority <= 9:
        raise ValueError('service units and priority are out of bounds')
    row = db.execute('''SELECT x.access_policy,x.owner_person,i.stage
                        FROM formation_instance_designs x JOIN formation_instances i ON i.id=x.instance
                        WHERE x.instance=?''', (instance,)).fetchone()
    if not row:
        raise ValueError('formation has no assigned compiled design')
    policy, owner, stage = row
    permitted = policy == 'public' or (policy == 'owner' and requester == owner)
    status = 'queued' if permitted and stage == 'active' else 'denied'
    detail = db.execute(
        '''INSERT OR REPLACE INTO formation_service_requests
           (instance,requester,service_kind,requested_units,priority,requested_year,status)
           VALUES(?,?,?,?,?,?,?)''',
        (instance, requester, service_kind, units, priority, year, status),
    )
    return detail.lastrowid


def _stacked_capacity(db, instance, site, kind, delivered):
    """Apply only the topology's declared stacking rule at a shared site."""
    row = db.execute('''SELECT d.stacking_rule FROM formation_instance_designs x
                        JOIN formation_designs d ON d.id=x.design WHERE x.instance=?''', (instance,)).fetchone()
    if not row:
        return 0
    rule = row[0]
    peers = db.execute('''SELECT i.id FROM formation_instances i
                          JOIN formation_instance_designs x ON x.instance=i.id
                          JOIN formation_designs d ON d.id=x.design
                          WHERE i.settlement=? AND i.array_kind=? AND i.stage='active'
                            AND d.stacking_rule=? ORDER BY i.id''', (site, kind, rule)).fetchall()
    rank = [p[0] for p in peers].index(instance) if any(p[0] == instance for p in peers) else 0
    if rule == 'exclusive':
        return delivered if rank == 0 else 0
    if rule == 'diminishing':
        return max(0, delivered // (rank + 1))
    return delivered


def _environmental_derate(db, instance, site, year, condition, link_condition):
    """Record a local regime shift instead of silently preserving old output."""
    qi_row = db.execute('SELECT qi FROM settlements WHERE id=?', (site,)).fetchone()
    qi = qi_row[0] if qi_row else 0
    disaster = db.execute('''SELECT coalesce(max(intensity),0) FROM disasters
                             WHERE settlement=? AND resolved IS NULL''', (site,)).fetchone()
    severity = max(0, 42 - qi) + min(35, (disaster[0] if disaster else 0)) + max(0, 55 - condition) // 3
    if severity <= 0:
        return link_condition
    trigger = 'disaster' if disaster and disaster[0] else ('low_qi' if qi < 42 else 'component_wear')
    loss = min(link_condition, max(1, severity // 8))
    new_link = link_condition - loss
    response = 'offline' if new_link == 0 else ('derated' if loss >= 3 else 'maintenance_due')
    db.execute('''INSERT OR IGNORE INTO formation_disruptions
                  (instance,year,trigger_kind,severity,capacity_lost,response) VALUES(?,?,?,?,?,?)''',
               (instance, year, trigger, min(100, severity), loss, response))
    db.execute('UPDATE formation_instance_designs SET link_condition_pct=? WHERE instance=?', (new_link, instance))
    return new_link


def _role_worker(db, site, role, year):
    """Select a living local worker while preserving annual assignment evidence."""
    profession = {'geomancer': 'scholar', 'architect': 'artisan', 'refiner': 'artisan',
                  'inscriber': 'scribe', 'maintainer': 'artisan'}[role]
    row = db.execute(
        '''SELECT p.id FROM people p LEFT JOIN professions f ON f.person=p.id AND f.profession=?
           WHERE p.home=? AND p.death IS NULL
             AND NOT EXISTS(SELECT 1 FROM formation_work_roles w
                            WHERE w.person=p.id AND w.year=? AND w.outcome='assigned')
           ORDER BY (f.qualified=1) DESC,p.comprehension DESC,p.id LIMIT 1''',
        (profession, site, year),
    ).fetchone()
    return row[0] if row else None


def _record_role(db, instance, site, role, year):
    worker = _role_worker(db, site, role, year)
    if worker is None:
        db.execute(
            '''INSERT OR IGNORE INTO formation_work_roles(instance,person,role,year,outcome,detail)
               SELECT ?,p.id,?,?,'unavailable','No local unassigned specialist was available.'
               FROM people p WHERE p.home=? AND p.death IS NULL ORDER BY p.id LIMIT 1''',
            (instance, role, year, site),
        )
        return False
    db.execute(
        '''INSERT OR IGNORE INTO formation_work_roles(instance,person,role,year,outcome,detail)
           VALUES(?,?,?,?, 'assigned','Assigned to the next physical formation phase.')''',
        (instance, worker, role, year),
    )
    return True


def _components_ready(db, instance):
    row = db.execute(
        '''SELECT count(*),sum(status IN ('installed','worn'))
           FROM formation_components WHERE instance=?''', (instance,)
    ).fetchone()
    return bool(row and row[0] and row[0] == (row[1] or 0))


def _step_formations(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        cnt = db.execute(
            "SELECT count(*) FROM formation_instances WHERE settlement=? AND stage<>'decommissioned'",
            (site_id,),
        ).fetchone()[0]
        if cnt < 2:
            rng = rng_for(seed, 'form-seed', site_id, year)
            kind = ARRAY_KINDS[rng.randrange(len(ARRAY_KINDS))]
            power = 4 + rng.randrange(9)
            cur = db.execute(
                '''INSERT INTO formation_instances
                   (settlement,array_kind,stage,power_budget,condition_pct,created_year)
                   VALUES(?,?,'surveyed',?,100,?)''',
                (site_id, kind, power, year),
            )
            fid = cur.lastrowid
            db.execute(
                '''INSERT INTO formation_anchors(instance,anchor_kind,installed_year,status)
                   VALUES(?,?,?,'active')''',
                (fid, ANCHOR_KINDS[rng.randrange(len(ANCHOR_KINDS))], year),
            )
    rows = db.execute(
        '''SELECT id,settlement,array_kind,stage,condition_pct,power_budget FROM formation_instances
           WHERE stage<>'decommissioned' ORDER BY id LIMIT 32'''
    ).fetchall()
    for fid, site, kind, stage, cond, power in rows:
        _ensure_components(db, fid, kind, year, seed)
        _assign_design(db, fid, kind, site, year)
        rng = rng_for(seed, 'form-step', fid, year)
        idx = STAGES.index(stage)
        if idx < 6:
            role = ROLE_BY_STAGE[stage]
            if not _record_role(db, fid, site, role, year):
                continue
            if stage == 'funded':
                db.execute(
                    '''UPDATE formation_components SET status='installed',installed_year=?
                       WHERE instance=? AND status='planned' ''', (year, fid)
                )
            if stage == 'constructed' and not _components_ready(db, fid):
                continue
            new_stage = STAGES[idx + 1]
            new_cond = cond
        elif stage == 'active':
            new_cond = max(0, cond - rng.randrange(6))
            new_stage = 'degraded' if new_cond < 60 else 'active'
        elif stage == 'degraded':
            if rng.randrange(100) < 35:
                new_cond = min(100, cond + 25)
                new_stage = 'active'
                db.execute(
                    "UPDATE formation_anchors SET status='replaced',replaced_year=? WHERE instance=? AND status='active'",
                    (year, fid),
                )
                db.execute(
                    '''INSERT INTO formation_anchors(instance,anchor_kind,installed_year,status)
                       VALUES(?,'core',?,'active')''',
                    (fid, year),
                )
            else:
                new_cond = max(0, cond - 8)
                new_stage = 'offline' if new_cond < 25 else 'degraded'
        else:
            new_cond = cond
            new_stage = 'decommissioned' if rng.randrange(100) < 10 else stage
        db.execute(
            'UPDATE formation_instances SET stage=?,condition_pct=? WHERE id=?',
            (new_stage, new_cond, fid),
        )
        if new_stage in ('active', 'degraded', 'offline'):
            available = max(0, power * new_cond // 100)
            link = db.execute(
                'SELECT link_condition_pct FROM formation_instance_designs WHERE instance=?', (fid,)
            ).fetchone()
            # Component and link condition both constrain delivery; neither is merely decorative.
            link_pct = link[0] if link else 0
            link_pct = _environmental_derate(db, fid, site, year, new_cond, link_pct)
            delivered = available * link_pct // 100
            delivered = _stacked_capacity(db, fid, site, kind, delivered)
            result = 'operational' if new_stage == 'active' else ('underpowered' if new_stage == 'degraded' else 'offline')
            effective = delivered if result == 'operational' else (delivered // 2 if result == 'underpowered' else 0)
            db.execute(
                '''INSERT OR REPLACE INTO formation_operation_log
                   (instance,year,power_available,power_required,active_effect,result)
                   VALUES(?,?,?,?,?,?)''',
                (fid, year, available, power, effective, result),
            )
            _allocate_services(db, fid, year, effective, new_stage)


def step(world, year):
    if not rules.get(world.db, 'formation-arrays-enabled'):
        return
    _step_formations(world.db, year, world.seed)


def inspect(db, page=1):
    """Display formation array instances, lifecycle stages, and condition."""
    for fid, site_id, kind, stage, power, cond, parent in page_rows(
        db,
        '''SELECT id,settlement,array_kind,stage,power_budget,condition_pct,parent_instance
           FROM formation_instances ORDER BY stage='active' DESC,id DESC''',
        (),
        page,
    ):
        par = f'#{parent}' if parent is not None else 'root'
        print(
            f'Formation #{fid} | site #{site_id} | {kind} | {stage} | '
            f'pwr {power} cond {cond}% | parent {par}'
        )


def inspect_layout(db, instance=None, page=1):
    """Show compiled topology and actual service delivery without exposing hidden world state."""
    if instance is None:
        sql, args = '''SELECT i.id,d.name,d.source_port,d.base_capacity,x.access_policy,
                              x.footprint_used,x.link_condition_pct
                       FROM formation_instances i JOIN formation_instance_designs x ON x.instance=i.id
                       JOIN formation_designs d ON d.id=x.design ORDER BY i.id DESC''', ()
    else:
        sql, args = '''SELECT i.id,d.name,d.source_port,d.base_capacity,x.access_policy,
                              x.footprint_used,x.link_condition_pct
                       FROM formation_instances i JOIN formation_instance_designs x ON x.instance=i.id
                       JOIN formation_designs d ON d.id=x.design WHERE i.id=? ORDER BY i.id DESC''', (instance,)
    for fid, name, source, cap, access, footprint, links in page_rows(db, sql, args, page):
        services = db.execute('''SELECT r.service_kind,coalesce(sum(a.allocated_units),0)
                                 FROM formation_service_allocations a JOIN formation_service_requests r ON r.id=a.request
                                 WHERE a.instance=? GROUP BY r.service_kind''', (fid,)).fetchall()
        delivered = ', '.join(f'{kind}:{units}' for kind, units in services) or 'none yet'
        print(f'Formation #{fid} | {name} | source {source} cap {cap} | {access} | footprint {footprint} | links {links}% | service {delivered}')
