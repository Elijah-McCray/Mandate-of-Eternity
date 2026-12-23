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
    rank_index INTEGER PRIMARY KEY CHECK(rank_index BETWEEN 0 AND 11),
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

# Rank IDs 0-4 are the original persisted simulation IDs. Do not renumber them.
MAX_LOCAL_REALM = 10
ASCENSION_BOUNDARY = 11
REALM_DEFAULTS = (
    (0, 'Mortal', 90, 'Ordinary body; martial proficiency independent.'),
    (1, 'Qi Refining', 120, 'Viable circulation or body path; first stable spiritual intake.'),
    (2, 'Foundation Establishment', 250, 'Coherent channels, purity, stability and structural foundation.'),
    (3, 'Golden Core', 500, 'Condensed core, comprehension and energy reserve.'),
    (4, 'Nascent Soul', 1000, 'Stable core, soul structure and Dao insight.'),
    (5, 'Soul Formation', 2500, 'Soul transformation and conceptual comprehension.'),
    (6, 'Void Refinement', 5000, 'Interaction with laws and compatible spiritual anatomy.'),
    (7, 'Dao Integration', 10000, 'Integrated personal Dao and stabilized structure.'),
    (8, 'Tribulation Transcendence', 25000, 'Advanced comprehension and tribulation preparation.'),
    (9, 'Great Ascension', 50000, 'Peak mortal synthesis.'),
    (10, 'Half-Step Immortal', 75000, 'Mature Dao and preparation for a boundary trial.'),
    (11, 'True Immortal', 100000, 'Abstract upper-realm boundary; not a local progression tier.'),
)
REALM_NAMES = tuple(row[1] for row in REALM_DEFAULTS)
ALIAS_DEFAULTS = (
    ('Body Tempering', 1, 'Body-path alternative for the first realm.'),
    ('Body Tempering / Qi Refining', 1, 'Original frontier label.'),
    ('Qi Condensation', 1, 'Alternative for Qi Refining.'),
    ('Core Formation', 3, 'Default alias for Golden Core.'),
    ('Mahayana', 9, 'Cultural alias for Great Ascension.'),
)


def realm_name(rank):
    return REALM_NAMES[rank] if isinstance(rank, int) and 0 <= rank < len(REALM_NAMES) else f'Unknown realm #{rank}'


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


def reconcile_catalog(db):
    """Correct obsolete display labels without changing person realm IDs."""
    db.execute("UPDATE realm_definitions SET canonical_name='legacy-rank-'||rank_index")
    for rank, name, cap_age, summary in REALM_DEFAULTS:
        db.execute("""INSERT INTO realm_definitions VALUES(?,?,?,?)
            ON CONFLICT(rank_index) DO UPDATE SET canonical_name=excluded.canonical_name,
            ceiling_age=excluded.ceiling_age,gate_summary=excluded.gate_summary""",
            (rank, name, cap_age, summary))
        db.execute('UPDATE realm_frontier SET canonical_name=?,reference_lifespan=? WHERE realm_rank=?',
                   (name, cap_age, rank))
    db.executemany("""INSERT INTO realm_aliases VALUES(?,?,?) ON CONFLICT(alias_name)
        DO UPDATE SET canonical_rank=excluded.canonical_rank,culture_note=excluded.culture_note""", ALIAS_DEFAULTS)
    db.execute("DELETE FROM realm_aliases WHERE alias_name IN (SELECT canonical_name FROM realm_definitions)")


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
