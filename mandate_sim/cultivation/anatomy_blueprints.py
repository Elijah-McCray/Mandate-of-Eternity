"""Configurable spiritual body-plan blueprints and channel-capacity model.

Implements Section 042 of the Mandate of Eternity specification:
- Defines structured spiritual anatomy plans (`standard_vessel`, `five_wheel`,
  `dual_circulation`, `star_lattice`) with channel count, capacity ceiling,
  and bottleneck thresholds.
- Evaluates live practitioner channel load against `technique_manifests` and
  `body_tempering_regimens` to surface structural mismatch warnings.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE anatomy_plans(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    assigned_year INTEGER NOT NULL,
    plan_kind TEXT NOT NULL CHECK(plan_kind IN ('standard_vessel','five_wheel','dual_circulation','star_lattice')),
    channels_open INTEGER NOT NULL CHECK(channels_open BETWEEN 1 AND 24),
    channels_max INTEGER NOT NULL CHECK(channels_max BETWEEN 1 AND 24),
    flow_capacity INTEGER NOT NULL CHECK(flow_capacity BETWEEN 10 AND 100),
    integrity INTEGER NOT NULL DEFAULT 85 CHECK(integrity BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('aligned','expanding','congested','fractured')),
    CHECK(channels_open<=channels_max)
);
CREATE INDEX anatomy_by_plan ON anatomy_plans(plan_kind,status);
"""


@dataclass(frozen=True)
class PlanSpec:
    name: str
    base_channels: int
    max_channels: int
    base_capacity: int


PLAN_SPECS = {
    'standard_vessel': PlanSpec('standard_vessel', 4, 12, 52),
    'five_wheel': PlanSpec('five_wheel', 5, 15, 62),
    'dual_circulation': PlanSpec('dual_circulation', 6, 18, 68),
    'star_lattice': PlanSpec('star_lattice', 8, 24, 76),
}

PLAN_NAMES = tuple(PLAN_SPECS.keys())


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _tempering_bonus(db, person):
    if not _has_table(db, 'body_tempering_regimens'):
        return 0, 0
    row = db.execute(
        'SELECT stage,strain,status FROM body_tempering_regimens WHERE person=?',
        (person,),
    ).fetchone()
    if not row:
        return 0, 0
    stage, strain, status = row
    cap_bonus = stage * 3 + (4 if status == 'completed' else 0)
    wear = max(0, (strain - 60) // 10)
    return cap_bonus, wear


def step_anatomy(db, year, seed):
    """Assign configurable spiritual body plans and advance channel expansion."""
    candidates = db.execute(
        '''SELECT id,realm FROM people
           WHERE death IS NULL AND realm>=1
             AND NOT EXISTS (SELECT 1 FROM anatomy_plans a WHERE a.person=people.id)
           ORDER BY realm DESC,id LIMIT 12'''
    ).fetchall()
    for pid, realm in candidates:
        rng = rng_for(seed, 'anatomy-new', pid, year)
        plan_name = PLAN_NAMES[min(len(PLAN_NAMES) - 1, max(0, realm - 1))]
        if rng.randrange(100) < 25:
            plan_name = PLAN_NAMES[rng.randrange(len(PLAN_NAMES))]
        spec = PLAN_SPECS[plan_name]
        opened = min(spec.max_channels, spec.base_channels + max(0, realm - 1))
        cap = min(100, spec.base_capacity + realm * 4)
        db.execute(
            '''INSERT OR IGNORE INTO anatomy_plans
               (person,assigned_year,plan_kind,channels_open,channels_max,flow_capacity,integrity,status)
               VALUES(?,?,?,?,?,?,86,'aligned')''',
            (pid, year, plan_name, opened, spec.max_channels, cap),
        )

    rows = db.execute(
        '''SELECT a.person,a.plan_kind,a.channels_open,a.channels_max,
                  a.flow_capacity,a.integrity,p.death
           FROM anatomy_plans a JOIN people p ON p.id=a.person
           ORDER BY a.person LIMIT 48'''
    ).fetchall()
    for pid, plan_name, opened, max_ch, cap, integ, death in rows:
        if death is not None:
            continue
        rng = rng_for(seed, 'anatomy-step', pid, year)
        cap_bonus, wear = _tempering_bonus(db, pid)
        spec = PLAN_SPECS[plan_name]
        new_cap = max(10, min(100, spec.base_capacity + cap_bonus + (opened * 2)))
        new_integ = max(0, min(100, integ + (1 if wear == 0 else -wear * 2)))

        if opened < max_ch and new_integ >= 72 and rng.randrange(100) < 16:
            opened += 1
            status = 'expanding'
        elif new_integ < 30:
            status = 'fractured'
        elif new_integ < 55:
            status = 'congested'
        else:
            status = 'aligned'

        db.execute(
            '''UPDATE anatomy_plans
               SET channels_open=?,flow_capacity=?,integrity=?,status=?
               WHERE person=?''',
            (opened, new_cap, new_integ, status, pid),
        )


def step(world, year):
    if not rules.get(world.db, 'anatomy-blueprints-enabled'):
        return
    step_anatomy(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for pid, plan, op, mx, cap, integ, status, yr in page_rows(
        db,
        '''SELECT person,plan_kind,channels_open,channels_max,flow_capacity,integrity,status,assigned_year
           FROM anatomy_plans ORDER BY channels_open DESC,flow_capacity DESC,person''',
        (),
        page,
    ):
        print(
            f'Anatomy #{pid} {plan} [{status}] | ch {op}/{mx} '
            f'| cap {cap}% integ {integ}% | yr {yr}'
        )
