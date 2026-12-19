"""Artifact wear repair, reinforcement, rebinding, and recycling lifecycle logs.

Implements Sections 022, 056, and 098 of the Mandate of Eternity specification:
- Records explicit maintenance interventions (`repair`, `reinforce`, `rebind`,
  `recycle`) against real `tracked_artifacts` rows without overwriting maker
  provenance or prior refinement history.
- Debits repair outlays strictly from `settlement_economy.treasury` when
  available and logs material-preserving retirement via `recycle`.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE artifact_maintenance_logs(
    id INTEGER PRIMARY KEY,
    artifact INTEGER NOT NULL REFERENCES tracked_artifacts(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    action_kind TEXT NOT NULL CHECK(action_kind IN ('repair','reinforce','rebind','recycle')),
    cost_paid INTEGER NOT NULL DEFAULT 0 CHECK(cost_paid>=0),
    condition_before INTEGER NOT NULL CHECK(condition_before BETWEEN 0 AND 100),
    condition_after INTEGER NOT NULL CHECK(condition_after BETWEEN 0 AND 100),
    detail TEXT NOT NULL
);
CREATE INDEX aml_by_artifact ON artifact_maintenance_logs(artifact,year DESC,id DESC);
CREATE INDEX aml_by_action ON artifact_maintenance_logs(action_kind,year DESC);
"""


@dataclass(frozen=True)
class MaintenanceOutcome:
    """Compact summary of an artifact maintenance event."""
    action: str
    condition_after: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_maintenance(db, year, seed):
    if not _has_table(db, 'tracked_artifacts'):
        return
    rows = db.execute(
        '''SELECT id,origin_site,status FROM tracked_artifacts
           WHERE status IN ('active','damaged','relic')
           ORDER BY id DESC LIMIT 24'''
    ).fetchall()
    has_se = _has_table(db, 'settlement_economy')
    for aid, site_id, status in rows:
        rng = rng_for(seed, 'art-maint', aid, year)
        if rng.randrange(100) >= 24:
            continue
        prev = db.execute(
            '''SELECT condition_after FROM artifact_maintenance_logs
               WHERE artifact=? ORDER BY year DESC,id DESC LIMIT 1''',
            (aid,),
        ).fetchone()
        before = prev[0] if prev else (48 if status == 'damaged' else 78)
        if before < 30 and rng.randrange(100) < 35:
            action = 'recycle'
            after = 0
            cost = 0
            detail = 'Retired damaged artifact; recovered scrap metal preserved.'
        elif before < 65:
            action = 'repair'
            cost = 3
            paid = (not has_se) or bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                    (cost, site_id, cost + 4),
                ).rowcount
            )
            if not paid:
                cost = 0
                after = max(0, before - 5)
                detail = 'Deferred repair due to treasury shortfall.'
            else:
                after = min(100, before + 22)
                detail = 'Repaired casing and stabilized qi seams.'
        else:
            action = 'reinforce' if rng.randrange(2) else 'rebind'
            cost = 2
            paid = (not has_se) or bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                    (cost, site_id, cost + 4),
                ).rowcount
            )
            if not paid:
                continue
            after = min(100, before + 8)
            detail = f'Performed routine {action} preserving provenance.'
        db.execute(
            '''INSERT INTO artifact_maintenance_logs
               (artifact,settlement,year,action_kind,cost_paid,condition_before,condition_after,detail)
               VALUES(?,?,?,?,?,?,?,?)''',
            (aid, site_id, year, action, cost, before, after, detail),
        )


def step(world, year):
    if not rules.get(world.db, 'artifact-maintenance-enabled'):
        return
    _step_maintenance(world.db, year, world.seed)


def inspect(db, page=1):
    """Display artifact maintenance, repair, reinforcement, and recycle logs."""
    for lid, aid, site_id, yr, act, cost, bef, aft, detail in page_rows(
        db,
        '''SELECT id,artifact,settlement,year,action_kind,cost_paid,condition_before,condition_after,detail
           FROM artifact_maintenance_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Maint #{lid} | artifact #{aid} (site #{site_id}) yr {yr} | '
            f'{act} (cost {cost}) | {bef}%->{aft}% | {detail}'
        )
