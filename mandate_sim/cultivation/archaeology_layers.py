"""Stratified ruin excavations, shaft stability, and artifact-recovery logs.

Implements Section 024 of the Mandate of Eternity specification:
- Opens multi-layer excavation sites (`upper`, `middle`, `sealed`, `sanctum`)
  seeded from open `convergence_leads` when available.
- Tracks shaft shoring integrity, depth progress, and collapse risks when
  local tremors occur in `earthquake_records`.
- Logs recovered finds with layer provenance and excavation state transitions.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE excavation_sites(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    current_layer TEXT NOT NULL CHECK(current_layer IN ('upper','middle','sealed','sanctum')),
    progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
    shoring_integrity INTEGER NOT NULL DEFAULT 82 CHECK(shoring_integrity BETWEEN 0 AND 100),
    finds_recovered INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','paused','collapsed','exhausted'))
);
CREATE TABLE excavation_finds(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES excavation_sites(id),
    year INTEGER NOT NULL,
    layer TEXT NOT NULL,
    find_kind TEXT NOT NULL CHECK(find_kind IN ('inscription','jade_fragment','bronze_vessel','map_shard','spirit_core')),
    condition INTEGER NOT NULL CHECK(condition BETWEEN 10 AND 100)
);
CREATE INDEX excav_by_site ON excavation_sites(settlement,status,id DESC);
CREATE INDEX excav_finds_by_site ON excavation_finds(site,year DESC,id DESC);
"""

LAYERS = ('upper', 'middle', 'sealed', 'sanctum')
FIND_KINDS = ('inscription', 'jade_fragment', 'bronze_vessel', 'map_shard', 'spirit_core')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _tremor(db, settlement, year):
    if not _has_table(db, 'earthquake_records'):
        return 0
    row = db.execute(
        'SELECT coalesce(max(magnitude),0) FROM earthquake_records WHERE settlement=? AND year=?',
        (settlement, year),
    ).fetchone()
    return row[0] if row else 0


def step_excavations(db, year, seed):
    """Open new excavation sites from convergence leads and advance active digs."""
    if _has_table(db, 'convergence_leads'):
        leads = db.execute(
            '''SELECT id,settlement FROM convergence_leads
               WHERE status='open' AND lead_kind IN ('ruin_opening','ancient_cache')
               ORDER BY confidence DESC LIMIT 4'''
        ).fetchall()
        for lid, site in leads:
            exists = db.execute(
                "SELECT 1 FROM excavation_sites WHERE settlement=? AND status IN ('active','paused') LIMIT 1",
                (site,),
            ).fetchone()
            if exists:
                continue
            db.execute(
                '''INSERT INTO excavation_sites
                   (settlement,opened_year,current_layer,progress,shoring_integrity,status)
                   VALUES(?,?,'upper',0,84,'active')''',
                (site, year),
            )
            db.execute("UPDATE convergence_leads SET status='investigated' WHERE id=?", (lid,))

    active = db.execute(
        '''SELECT id,settlement,current_layer,progress,shoring_integrity,finds_recovered
           FROM excavation_sites WHERE status IN ('active','paused') ORDER BY id'''
    ).fetchall()
    for eid, site, layer, prog, shoring, finds in active:
        rng = rng_for(seed, 'excav-step', eid, year)
        mag = _tremor(db, site, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=15',
                (site,),
            ).rowcount
        )
        new_shoring = max(0, min(100, shoring + (4 if paid else -5) - mag * 8))
        if new_shoring == 0:
            db.execute(
                "UPDATE excavation_sites SET shoring_integrity=0,status='collapsed' WHERE id=?",
                (eid,),
            )
            continue
        if new_shoring < 32:
            db.execute(
                "UPDATE excavation_sites SET shoring_integrity=?,status='paused' WHERE id=?",
                (new_shoring, eid),
            )
            continue

        new_prog = min(100, prog + (16 if paid else 8) + rng.randrange(8))
        new_layer = layer
        status = 'active'
        if new_prog >= 35 and rng.randrange(100) < 42:
            kind = FIND_KINDS[rng.randrange(len(FIND_KINDS))]
            cond = max(15, min(100, 45 + rng.randrange(50)))
            db.execute(
                '''INSERT INTO excavation_finds(site,year,layer,find_kind,condition)
                   VALUES(?,?,?,?,?)''',
                (eid, year, layer, kind, cond),
            )
            finds += 1

        if new_prog >= 100:
            idx = LAYERS.index(layer)
            if idx < len(LAYERS) - 1:
                new_layer = LAYERS[idx + 1]
                new_prog = 0
            else:
                status = 'exhausted'

        db.execute(
            '''UPDATE excavation_sites
               SET current_layer=?,progress=?,shoring_integrity=?,finds_recovered=?,status=?
               WHERE id=?''',
            (new_layer, new_prog, new_shoring, finds, status, eid),
        )


def step(world, year):
    if not rules.get(world.db, 'archaeology-layers-enabled'):
        return
    step_excavations(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for eid, site, yr, layer, prog, shoring, finds, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,current_layer,progress,shoring_integrity,
                  finds_recovered,status
           FROM excavation_sites ORDER BY finds_recovered DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Excav #{eid} site #{site} [{status}] layer={layer} ({prog}%) '
            f'| shoring {shoring}% | {finds} finds | opened {yr}'
        )
