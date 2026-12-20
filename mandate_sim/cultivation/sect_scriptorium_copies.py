"""Physical scripture manuscript copying, fidelity drift, and archival decay.

Implements Sections 016, 047, and 102 of the Mandate of Eternity specification:
- Records distinct physical copies (`physical_scriptorium_copies`) produced by living
  scribes with explicit fidelity scores (`0..100`) and parent-copy lineage.
- Models gradual wear and occasional loss so knowledge survival depends on
  maintained physical copies or trained stewards.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE physical_scriptorium_copies(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    scribe INTEGER NOT NULL REFERENCES people(id),
    parent_copy INTEGER REFERENCES physical_scriptorium_copies(id),
    copied_year INTEGER NOT NULL,
    text_kind TEXT NOT NULL CHECK(text_kind IN ('manual','commentary','recipe_book','chronicle','law_digest')),
    fidelity_pct INTEGER NOT NULL CHECK(fidelity_pct BETWEEN 0 AND 100),
    condition_pct INTEGER NOT NULL CHECK(condition_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('intact','worn','lost')),
    CHECK(parent_copy IS NULL OR parent_copy<>id)
);
CREATE INDEX sc_copy_site_status ON physical_scriptorium_copies(settlement,status,text_kind);
"""

TEXT_KINDS = ('manual', 'commentary', 'recipe_book', 'chronicle', 'law_digest')


@dataclass(frozen=True)
class CopyState:
    """Compact summary of a physical manuscript copy."""
    fidelity_pct: int
    condition_pct: int
    status: str


def _status_for(cond):
    if cond <= 0:
        return 'lost'
    if cond < 45:
        return 'worn'
    return 'intact'


def _step_copies(db, year, seed):
    rows = db.execute(
        "SELECT id,condition_pct FROM physical_scriptorium_copies WHERE status<>'lost' ORDER BY id LIMIT 32"
    ).fetchall()
    for cid, cond in rows:
        rng = rng_for(seed, 'copy-wear', cid, year)
        wear = 1 + rng.randrange(4)
        after = max(0, cond - wear)
        db.execute(
            'UPDATE physical_scriptorium_copies SET condition_pct=?,status=? WHERE id=?',
            (after, _status_for(after), cid),
        )
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 10').fetchall()
    for (site_id,) in sites:
        rng = rng_for(seed, 'copy-make', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        scribe = db.execute(
            '''SELECT id,comprehension FROM people
               WHERE home=? AND death IS NULL
               ORDER BY comprehension DESC,id LIMIT 1''',
            (site_id,),
        ).fetchone()
        if not scribe:
            continue
        pid, comp = scribe
        parent = db.execute(
            '''SELECT id,text_kind,fidelity_pct FROM physical_scriptorium_copies
               WHERE settlement=? AND status<>'lost'
               ORDER BY fidelity_pct DESC,id DESC LIMIT 1''',
            (site_id,),
        ).fetchone()
        if parent:
            p_id, t_kind, p_fid = parent
            drift = max(0, 6 - (comp // 20))
            fid = max(20, min(100, p_fid - drift + rng.randrange(3)))
        else:
            p_id = None
            t_kind = TEXT_KINDS[rng.randrange(len(TEXT_KINDS))]
            fid = max(65, min(100, 75 + (comp // 5)))
        db.execute(
            '''INSERT INTO physical_scriptorium_copies
               (settlement,scribe,parent_copy,copied_year,text_kind,fidelity_pct,condition_pct,status)
               VALUES(?,?,?,?,?,?,100,'intact')''',
            (site_id, pid, p_id, year, t_kind, fid),
        )


def step(world, year):
    if not rules.get(world.db, 'scriptorium-copies-enabled'):
        return
    _step_copies(world.db, year, world.seed)


def inspect(db, page=1):
    """Display physical manuscript copies, parent lineage, and fidelity."""
    for cid, site_id, scribe, p_id, yr, kind, fid, cond, status in page_rows(
        db,
        '''SELECT id,settlement,scribe,parent_copy,copied_year,text_kind,fidelity_pct,condition_pct,status
           FROM physical_scriptorium_copies ORDER BY copied_year DESC,id DESC''',
        (),
        page,
    ):
        par = f'#{p_id}' if p_id is not None else 'orig'
        print(
            f'Copy #{cid} | site #{site_id} scribe #{scribe} ({par}) | '
            f'{kind} yr {yr} | fid {fid}% cond {cond}% | {status}'
        )
