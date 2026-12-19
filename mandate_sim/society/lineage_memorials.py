"""Physical founder memorials, ancestral halls, steles, and preservation decay.

Implements Sections 007, 075, and 092 of the Mandate of Eternity specification:
- Records lasting physical `lineage_memorials` (`statue`, `ancestral_hall`,
  `stone_stele`, `cenotaph`) erected for actual deceased cultivators
  (`people.death IS NOT NULL`).
- Models gradual weathering versus active tending without deleting ruins.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE lineage_memorials(
    id INTEGER PRIMARY KEY,
    honoree INTEGER NOT NULL UNIQUE REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    memorial_kind TEXT NOT NULL CHECK(memorial_kind IN ('statue','ancestral_hall','stone_stele','cenotaph')),
    erected_year INTEGER NOT NULL,
    condition_pct INTEGER NOT NULL CHECK(condition_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('tended','weathered','ruined'))
);
CREATE INDEX lm_by_site_status ON lineage_memorials(settlement,status,id DESC);
"""

KINDS = ('statue', 'ancestral_hall', 'stone_stele', 'cenotaph')


@dataclass(frozen=True)
class MemorialState:
    """Compact preservation snapshot for a physical memorial."""
    condition_pct: int
    status: str


def _status_for(cond):
    if cond >= 65:
        return 'tended'
    if cond >= 25:
        return 'weathered'
    return 'ruined'


def _erect_memorials(db, year, seed):
    candidates = db.execute(
        '''SELECT p.id,p.home,p.realm FROM people p
           WHERE p.death IS NOT NULL AND p.realm>=2
             AND NOT EXISTS (SELECT 1 FROM lineage_memorials lm WHERE lm.honoree=p.id)
           ORDER BY p.realm DESC,p.death DESC,p.id LIMIT 8'''
    ).fetchall()
    for pid, site_id, realm in candidates:
        rng = rng_for(seed, 'memorial-erect', pid, year)
        if rng.randrange(100) >= 35:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        db.execute(
            '''INSERT OR IGNORE INTO lineage_memorials
               (honoree,settlement,memorial_kind,erected_year,condition_pct,status)
               VALUES(?,?,?,?,95,'tended')''',
            (pid, site_id, kind, year),
        )


def _step_memorials(db, year, seed):
    rows = db.execute(
        'SELECT id,condition_pct FROM lineage_memorials ORDER BY id LIMIT 32'
    ).fetchall()
    for mid, cond in rows:
        rng = rng_for(seed, 'memorial-tend', mid, year)
        if rng.randrange(100) < 30:
            after = min(100, cond + 6)
        else:
            after = max(0, cond - 2)
        db.execute(
            'UPDATE lineage_memorials SET condition_pct=?,status=? WHERE id=?',
            (after, _status_for(after), mid),
        )


def step(world, year):
    if not rules.get(world.db, 'lineage-memorials-enabled'):
        return
    _step_memorials(world.db, year, world.seed)
    _erect_memorials(world.db, year, world.seed)


def inspect(db, page=1):
    """Display erected lineage memorials, kinds, and preservation state."""
    for mid, hon, site_id, kind, ey, cond, status in page_rows(
        db,
        '''SELECT id,honoree,settlement,memorial_kind,erected_year,condition_pct,status
           FROM lineage_memorials ORDER BY erected_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Memorial #{mid} | person #{hon} (site #{site_id}) | {kind} '
            f'yr {ey} | cond {cond}% | {status}'
        )
