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
            result = 'operational' if new_stage == 'active' else ('underpowered' if new_stage == 'degraded' else 'offline')
            db.execute(
                '''INSERT OR REPLACE INTO formation_operation_log
                   (instance,year,power_available,power_required,active_effect,result)
                   VALUES(?,?,?,?,?,?)''',
                (fid, available, power, available if result == 'operational' else available // 2, result),
            )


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
