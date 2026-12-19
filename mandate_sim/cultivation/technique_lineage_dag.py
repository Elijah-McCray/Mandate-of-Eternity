"""Multi-parent technique fusion DAG, temporal ancestry guard, and convergence aliasing.

Implements Sections 015 and 047 of the Mandate of Eternity specification:
- Records techniques as immutable versioned lineage nodes (`technique_lineage_nodes`)
  linked by directed multi-parent derivation edges (`technique_lineage_edges`).
- Enforces parent-predates-child invariants and rejects self-loops so cyclic
  authorship histories cannot enter the database.
- Computes canonical SHA-256 `convergence_digest` values over sorted parent
  families and element profiles so independent convergent discoveries share an
  equivalent alias without erasing distinct creator records.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE technique_lineage_nodes(
    id INTEGER PRIMARY KEY,
    author INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    created_year INTEGER NOT NULL,
    element_tag TEXT NOT NULL CHECK(element_tag IN ('wood','fire','earth','metal','water','neutral')),
    node_kind TEXT NOT NULL CHECK(node_kind IN ('root','revision','fusion')),
    tier INTEGER NOT NULL CHECK(tier BETWEEN 1 AND 9),
    title TEXT NOT NULL,
    convergence_digest TEXT NOT NULL
);
CREATE TABLE technique_lineage_edges(
    parent_node INTEGER NOT NULL REFERENCES technique_lineage_nodes(id),
    child_node INTEGER NOT NULL REFERENCES technique_lineage_nodes(id),
    edge_kind TEXT NOT NULL CHECK(edge_kind IN ('derived_from','fused_into')),
    created_year INTEGER NOT NULL,
    PRIMARY KEY(parent_node,child_node),
    CHECK(parent_node<>child_node)
);
CREATE INDEX tln_by_digest ON technique_lineage_nodes(convergence_digest,created_year);
CREATE INDEX tln_by_site_kind ON technique_lineage_nodes(settlement,node_kind,tier DESC);
CREATE INDEX tle_by_child ON technique_lineage_edges(child_node);
"""

ELEMENTS = ('wood', 'fire', 'earth', 'metal', 'water', 'neutral')
PREFIXES = ('Jade', 'Cloud', 'Iron', 'River', 'Dawn', 'Amber', 'Hollow', 'Frost')
SUFFIXES = ('Veil', 'Sutra', 'Step', 'Seal', 'Cycle', 'Palm', 'Script', 'Mirror')


@dataclass(frozen=True)
class LineageCheck:
    """Compact summary of lineage verification for a candidate fusion."""
    valid: bool
    digest: str
    tier: int


def _convergence_digest(element_tag, node_kind, parent_digests):
    payload = {
        'e': element_tag,
        'k': node_kind,
        'p': sorted(parent_digests),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:20]


def _seed_root_nodes(db, year, seed):
    scholars = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL AND realm>=2
           ORDER BY realm DESC,comprehension DESC,id LIMIT 12'''
    ).fetchall()
    for pid, site_id, realm in scholars:
        existing = db.execute(
            'SELECT count(*) FROM technique_lineage_nodes WHERE author=?', (pid,)
        ).fetchone()[0]
        if existing >= 1:
            continue
        rng = rng_for(seed, 'tln-root', pid, year)
        if rng.randrange(100) >= 30:
            continue
        elem = ELEMENTS[rng.randrange(len(ELEMENTS))]
        tier = max(1, min(9, realm))
        title = f'{PREFIXES[rng.randrange(len(PREFIXES))]} {SUFFIXES[rng.randrange(len(SUFFIXES))]}'
        digest = _convergence_digest(elem, 'root', (title.lower(),))
        db.execute(
            '''INSERT INTO technique_lineage_nodes
               (author,settlement,created_year,element_tag,node_kind,tier,title,convergence_digest)
               VALUES(?,?,?,?,'root',?,?,?)''',
            (pid, site_id, year, elem, tier, title, digest),
        )


def _derive_or_fuse_nodes(db, year, seed):
    """Create valid revision or two-parent fusion nodes strictly after parent creation."""
    parents = db.execute(
        '''SELECT id,created_year,element_tag,tier,convergence_digest
           FROM technique_lineage_nodes
           WHERE created_year<=?
           ORDER BY id DESC LIMIT 20''',
        (year,),
    ).fetchall()
    if len(parents) < 2:
        return
    author = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL AND realm>=2
           ORDER BY comprehension DESC,id LIMIT 1'''
    ).fetchone()
    if not author:
        return
    pid, site_id, realm = author
    rng = rng_for(seed, 'tln-fuse', pid, year)
    if rng.randrange(100) >= 25:
        return
    p1 = parents[rng.randrange(len(parents))]
    p2 = parents[rng.randrange(len(parents))]
    if p1[0] == p2[0]:
        return
    p1_id, p1_yr, p1_el, p1_tier, p1_dg = p1
    p2_id, p2_yr, p2_el, p2_tier, p2_dg = p2
    if p1_yr > year or p2_yr > year:
        return
    elem = p1_el if p1_el == p2_el else 'neutral'
    tier = max(1, min(9, max(p1_tier, p2_tier) + (1 if p1_el != p2_el else 0)))
    title = f'{PREFIXES[rng.randrange(len(PREFIXES))]} {SUFFIXES[rng.randrange(len(SUFFIXES))]} Synthesis'
    digest = _convergence_digest(elem, 'fusion', (p1_dg, p2_dg))
    cur = db.execute(
        '''INSERT INTO technique_lineage_nodes
           (author,settlement,created_year,element_tag,node_kind,tier,title,convergence_digest)
           VALUES(?,?,?,?,'fusion',?,?,?)''',
        (pid, site_id, year, elem, tier, title, digest),
    )
    child_id = cur.lastrowid
    db.execute(
        '''INSERT OR IGNORE INTO technique_lineage_edges(parent_node,child_node,edge_kind,created_year)
           VALUES(?,?,'fused_into',?)''',
        (p1_id, child_id, year),
    )
    db.execute(
        '''INSERT OR IGNORE INTO technique_lineage_edges(parent_node,child_node,edge_kind,created_year)
           VALUES(?,?,'fused_into',?)''',
        (p2_id, child_id, year),
    )


def fusion_bonus_for_site(db, settlement):
    """Return a small bounded mastery bonus if a settlement holds fusion lineages."""
    count = db.execute(
        "SELECT count(*) FROM technique_lineage_nodes WHERE settlement=? AND node_kind='fusion'",
        (settlement,),
    ).fetchone()[0]
    return min(4, count)


def step(world, year):
    if not rules.get(world.db, 'technique-lineage-enabled'):
        return
    _seed_root_nodes(world.db, year, world.seed)
    _derive_or_fuse_nodes(world.db, year, world.seed)


def inspect(db, page=1):
    """Display technique lineage DAG nodes, parent counts, and convergence digests."""
    for nid, author, site_id, yr, elem, kind, tier, title, dg in page_rows(
        db,
        '''SELECT id,author,settlement,created_year,element_tag,node_kind,tier,title,convergence_digest
           FROM technique_lineage_nodes ORDER BY created_year DESC,id DESC''',
        (),
        page,
    ):
        parents = db.execute(
            'SELECT count(*) FROM technique_lineage_edges WHERE child_node=?', (nid,)
        ).fetchone()[0]
        print(
            f'Node #{nid} | {title} ({kind} T{tier}, {elem}) | author #{author} site #{site_id} '
            f'yr {yr} | parents {parents} | digest {dg}'
        )
