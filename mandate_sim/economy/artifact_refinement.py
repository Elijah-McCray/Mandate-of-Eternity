"""Controlled artifact refinement attempts preserving identity and consuming lots.

Implements Section 98 of the Mandate of Eternity specification:
- Refines existing `tracked_artifacts` by consuming 1 unit of `ore` or `stone`
  from `material_lots` at the same settlement (atomic guard `remaining_qty>=1`).
- Updates artifact grade on success or integrity on setback without cloning IDs.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE artifact_refinements(
    id INTEGER PRIMARY KEY,
    artifact INTEGER NOT NULL REFERENCES tracked_artifacts(id),
    material_lot INTEGER REFERENCES material_lots(id),
    year INTEGER NOT NULL,
    grade_before INTEGER NOT NULL,
    grade_after INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('upgraded','stabilized','damaged'))
);
CREATE INDEX art_ref_by_art ON artifact_refinements(artifact,year DESC,id DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_refinements(db, year, seed):
    """Attempt controlled refinement on intact/worn tracked artifacts."""
    if not _has_table(db, 'tracked_artifacts') or not _has_table(db, 'material_lots'):
        return
    arts = db.execute(
        '''SELECT id,current_site,grade,integrity FROM tracked_artifacts
           WHERE status IN ('intact','worn') AND grade<95
           ORDER BY grade ASC,id LIMIT 8'''
    ).fetchall()
    for aid, site, grade, integ in arts:
        rng = rng_for(seed, 'art-refine', aid, year)
        if rng.randrange(100) >= 24:
            continue
        lot = db.execute(
            '''SELECT id,grade FROM available_material_lots
               WHERE current_site=? AND material IN ('ore','stone') AND remaining_qty>=1
               ORDER BY grade DESC,id LIMIT 1''',
            (site,),
        ).fetchone()
        if not lot:
            continue
        consumed = db.execute(
            '''UPDATE material_lots
               SET consumed_qty=consumed_qty+1,remaining_qty=remaining_qty-1,
                   status=CASE WHEN remaining_qty-1=0 THEN 'exhausted' ELSE 'partial' END
               WHERE id=? AND remaining_qty>=1''',
            (lot[0],),
        ).rowcount
        if not consumed:
            continue
        db.execute('''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                      VALUES(?,?,'consumed',1,?,?)''', (lot[0],year,site,f'Artifact refinement #{aid}.'))
        chance = min(90, 42 + lot[1] // 3 + integ // 6)
        roll = rng.randrange(100)
        if roll < chance:
            after = min(100, grade + 3 + int(lot[1] >= 75) * 2)
            outcome = 'upgraded'
            db.execute(
                'UPDATE tracked_artifacts SET grade=?,integrity=min(100,integrity+4) WHERE id=?',
                (after, aid),
            )
        elif roll < 86:
            after = grade
            outcome = 'stabilized'
            db.execute(
                'UPDATE tracked_artifacts SET integrity=min(100,integrity+2) WHERE id=?',
                (aid,),
            )
        else:
            after = max(10, grade - 2)
            outcome = 'damaged'
            db.execute(
                'UPDATE tracked_artifacts SET grade=?,integrity=max(0,integrity-10) WHERE id=?',
                (after, aid),
            )
        db.execute(
            '''INSERT INTO artifact_refinements(artifact,material_lot,year,grade_before,grade_after,outcome)
               VALUES(?,?,?,?,?,?)''',
            (aid, lot[0], year, grade, after, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'artifact-refinement-enabled'):
        return
    step_refinements(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for rid, aid, lid, yr, g0, g1, out in page_rows(
        db,
        '''SELECT id,artifact,material_lot,year,grade_before,grade_after,outcome
           FROM artifact_refinements ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Refine #{rid} art #{aid} lot #{lid or "-"} yr {yr} [{out}] '
            f'| Q{g0}->Q{g1}'
        )
