"""Persistent cultivator inner-world apertures, stability decay, and remnant archival.

Implements Sections 019, 050, and 088 of the Mandate of Eternity specification:
- Models high-realm inner worlds (`inner_world_apertures`) as persistent world-state
  objects with explicit stability, aperture tier, and owner continuity.
- Degrades stability under severe meridian strain and transitions ownerless
  worlds to `remnant` rather than deleting them, preserving historical sites.
- Feeds `breakthrough_pipeline.py` with a bounded stability modifier.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE inner_world_apertures(
    id INTEGER PRIMARY KEY,
    owner INTEGER NOT NULL UNIQUE REFERENCES people(id),
    anchor_site INTEGER NOT NULL REFERENCES settlements(id),
    formed_year INTEGER NOT NULL,
    aperture_tier INTEGER NOT NULL CHECK(aperture_tier BETWEEN 1 AND 5),
    stability INTEGER NOT NULL CHECK(stability BETWEEN 0 AND 100),
    law_focus TEXT NOT NULL CHECK(law_focus IN ('vitality','flame','mountain','stream','iron','void')),
    status TEXT NOT NULL CHECK(status IN ('nascent','stable','fractured','remnant'))
);
CREATE TABLE inner_world_logs(
    id INTEGER PRIMARY KEY,
    inner_world INTEGER NOT NULL REFERENCES inner_world_apertures(id),
    year INTEGER NOT NULL,
    stability_after INTEGER NOT NULL CHECK(stability_after BETWEEN 0 AND 100),
    event_code TEXT NOT NULL CHECK(event_code IN ('FORMED','STABILIZED','FRACTURED','REMNANT_ARCHIVED')),
    detail TEXT NOT NULL
);
CREATE INDEX iw_by_status ON inner_world_apertures(status,stability DESC);
CREATE INDEX iwl_by_world ON inner_world_logs(inner_world,year DESC,id DESC);
"""

LAWS = ('vitality', 'flame', 'mountain', 'stream', 'iron', 'void')


@dataclass(frozen=True)
class InnerWorldState:
    """Compact stability snapshot for breakthrough and continuity checks."""
    stability: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seed_inner_worlds(db, year, seed):
    candidates = db.execute(
        '''SELECT p.id,p.home,p.realm FROM people p
           WHERE p.death IS NULL AND p.realm>=3
             AND NOT EXISTS (SELECT 1 FROM inner_world_apertures iw WHERE iw.owner=p.id)
           ORDER BY p.realm DESC,p.id LIMIT 12'''
    ).fetchall()
    for pid, site_id, realm in candidates:
        rng = rng_for(seed, 'inner-world-seed', pid, year)
        if rng.randrange(100) >= 35:
            continue
        law = LAWS[rng.randrange(len(LAWS))]
        tier = max(1, min(5, realm - 2))
        stab = 48 + rng.randrange(25)
        status = 'stable' if stab >= 60 else 'nascent'
        cur = db.execute(
            '''INSERT OR IGNORE INTO inner_world_apertures
               (owner,anchor_site,formed_year,aperture_tier,stability,law_focus,status)
               VALUES(?,?,?,?,?,?,?)''',
            (pid, site_id, year, tier, stab, law, status),
        )
        if cur.rowcount:
            db.execute(
                '''INSERT INTO inner_world_logs(inner_world,year,stability_after,event_code,detail)
                   VALUES(?,?,?,'FORMED',?)''',
                (cur.lastrowid, year, stab, f'Formed {law} inner world (T{tier}).'),
            )


def _step_inner_worlds(db, year, seed):
    rows = db.execute(
        '''SELECT iw.id,iw.owner,iw.stability,iw.status,p.death
           FROM inner_world_apertures iw
           JOIN people p ON p.id=iw.owner
           WHERE iw.status<>'remnant'
           ORDER BY iw.id LIMIT 32'''
    ).fetchall()
    has_strain = _has_table(db, 'meridian_strain_records')
    for wid, owner, stab, status, death in rows:
        if death is not None:
            new_stab = max(10, stab // 2)
            db.execute(
                "UPDATE inner_world_apertures SET stability=?,status='remnant' WHERE id=?",
                (new_stab, wid),
            )
            db.execute(
                '''INSERT INTO inner_world_logs(inner_world,year,stability_after,event_code,detail)
                   VALUES(?,?,?,'REMNANT_ARCHIVED','Owner passed; inner world archived as remnant.')''',
                (wid, year, new_stab),
            )
            continue
        strain_hit = 0
        if has_strain:
            srow = db.execute(
                'SELECT strain_load FROM meridian_strain_records WHERE person=?', (owner,)
            ).fetchone()
            if srow and srow[0] >= 55:
                strain_hit = (srow[0] - 45) // 6
        rng = rng_for(seed, 'inner-world-step', wid, year)
        if strain_hit > 0:
            after = max(0, stab - strain_hit)
            ev_code = 'FRACTURED'
            detail = f'Meridian strain eroded stability by {strain_hit}.'
        else:
            after = min(100, stab + 1 + rng.randrange(3))
            ev_code = 'STABILIZED'
            detail = 'Quiet cultivation reinforced inner aperture.'
        if after < 30:
            new_status = 'fractured'
        elif after >= 60:
            new_status = 'stable'
        else:
            new_status = 'nascent'
        db.execute(
            'UPDATE inner_world_apertures SET stability=?,status=? WHERE id=?',
            (after, new_status, wid),
        )
        if new_status != status or strain_hit > 0:
            db.execute(
                '''INSERT INTO inner_world_logs(inner_world,year,stability_after,event_code,detail)
                   VALUES(?,?,?,?,?)''',
                (wid, year, after, ev_code, detail),
            )


def step(world, year):
    if not rules.get(world.db, 'inner-worlds-enabled'):
        return
    _step_inner_worlds(world.db, year, world.seed)
    _seed_inner_worlds(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active inner worlds, law focuses, stability, and archived remnants."""
    for wid, owner, site_id, fy, tier, stab, law, status in page_rows(
        db,
        '''SELECT id,owner,anchor_site,formed_year,aperture_tier,stability,law_focus,status
           FROM inner_world_apertures ORDER BY status='remnant' ASC,stability DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'InnerWorld #{wid} | owner #{owner} (site #{site_id}) yr {fy} | '
            f'{law} T{tier} | stab {stab}/100 | {status}'
        )
