"""Canonical realm catalog, ceiling-age defaults, and cultural alias deduplication.

Implements Sections 013, 044, and 066 of the Mandate of Eternity specification:
- Stores the authoritative progression ladder (`realm_definitions`) with
  fictional ceiling-age defaults (not guaranteed actual lifespans) and entry
  gate summaries.
- Maps cultural/regional aliases (`realm_aliases`, e.g. `Core Formation` ->
  `Golden Core`, `Great Ascension` -> `Mahayana`) to the canonical realm rank
  so aliases never create duplicate progression tiers.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE realm_definitions(
    rank_index INTEGER PRIMARY KEY CHECK(rank_index BETWEEN 0 AND 9),
    canonical_name TEXT NOT NULL UNIQUE,
    ceiling_age INTEGER NOT NULL CHECK(ceiling_age>0),
    gate_summary TEXT NOT NULL
);
CREATE TABLE realm_aliases(
    alias_name TEXT PRIMARY KEY,
    canonical_rank INTEGER NOT NULL REFERENCES realm_definitions(rank_index),
    culture_note TEXT NOT NULL
);
"""

REALM_DEFAULTS = (
    (0, 'Mortal', 90, 'Ordinary body; martial proficiency independent.'),
    (1, 'Body Tempering', 120, 'Viable circulation or body path; endurance and foundation preparation.'),
    (2, 'Qi Condensation', 150, 'Compatible intake, first stable Qi pool, functioning method.'),
    (3, 'Foundation Establishment', 250, 'Coherent network, sufficient purity/stability, foundation design.'),
    (4, 'Golden Core', 500, 'Condensed core structure, adequate comprehension, energy reserve.'),
    (5, 'Nascent Soul', 1000, 'Stable core, coherent soul structure, required Dao insight.'),
    (6, 'Soul Formation', 2500, 'Soul transformation, conceptual comprehension, valid chapters.'),
    (7, 'Void Refinement', 5000, 'Deeper law interaction and compatible spiritual anatomy.'),
    (8, 'Dao Integration', 9000, 'Integrated personal Dao and stabilized inner aperture.'),
    (9, 'Mahayana', 15000, 'Peak mortal synthesis approaching ascension threshold.'),
)

ALIAS_DEFAULTS = (
    ('Core Formation', 4, 'Default alias for Golden Core; not a separate realm.'),
    ('Great Ascension', 9, 'Cultural naming alternative for Mahayana.'),
)


@dataclass(frozen=True)
class RealmInfo:
    """Canonical definition resolved for a realm name or alias."""
    rank_index: int
    canonical_name: str
    ceiling_age: int


def resolve_realm(db, name_or_alias):
    """Resolve a canonical realm name or cultural alias to its single rank."""
    row = db.execute(
        '''SELECT rank_index,canonical_name,ceiling_age
           FROM realm_definitions WHERE lower(canonical_name)=lower(?)''',
        (name_or_alias,),
    ).fetchone()
    if row:
        return RealmInfo(*row)
    row = db.execute(
        '''SELECT r.rank_index,r.canonical_name,r.ceiling_age
           FROM realm_aliases a JOIN realm_definitions r ON r.rank_index=a.canonical_rank
           WHERE lower(a.alias_name)=lower(?)''',
        (name_or_alias,),
    ).fetchone()
    return RealmInfo(*row) if row else None


def _ensure_catalog(db):
    for rank, name, cap_age, summary in REALM_DEFAULTS:
        db.execute(
            '''INSERT OR IGNORE INTO realm_definitions(rank_index,canonical_name,ceiling_age,gate_summary)
               VALUES(?,?,?,?)''',
            (rank, name, cap_age, summary),
        )
    for alias, rank, note in ALIAS_DEFAULTS:
        db.execute(
            '''INSERT OR IGNORE INTO realm_aliases(alias_name,canonical_rank,culture_note)
               VALUES(?,?,?)''',
            (alias, rank, note),
        )


def step(world, year):
    if not rules.get(world.db, 'realm-catalog-enabled'):
        return
    _ensure_catalog(world.db)


def inspect(db, page=1):
    """Display canonical cultivation realms, ceiling ages, and aliases."""
    for rank, name, cap_age, summary in page_rows(
        db,
        '''SELECT rank_index,canonical_name,ceiling_age,gate_summary
           FROM realm_definitions ORDER BY rank_index''',
        (),
        page,
    ):
        aliases = [
            r[0]
            for r in db.execute(
                'SELECT alias_name FROM realm_aliases WHERE canonical_rank=? ORDER BY alias_name',
                (rank,),
            ).fetchall()
        ]
        al_str = f" [aliases: {', '.join(aliases)}]" if aliases else ''
        print(f'R{rank} | {name} (ceiling {cap_age}y){al_str} | {summary}')
