"""Spirit-beast breeding pedigrees, temporal ancestry guards, and aptitude inheritance.

Implements Sections 023, 054, and 100 of the Mandate of Eternity specification:
- Tracks explicit `beast_pedigrees` linking offspring to real `spirit_beasts`
  parents without cycles or self-parenting.
- Computes bounded inherited aptitude (`1..100`) from parent records plus minor
  deterministic variation.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE beast_pedigrees(
    beast INTEGER PRIMARY KEY REFERENCES spirit_beasts(id),
    parent_a INTEGER REFERENCES spirit_beasts(id),
    parent_b INTEGER REFERENCES spirit_beasts(id),
    generation INTEGER NOT NULL DEFAULT 1 CHECK(generation>=1),
    aptitude_score INTEGER NOT NULL CHECK(aptitude_score BETWEEN 1 AND 100),
    recorded_year INTEGER NOT NULL,
    CHECK(parent_a IS NULL OR parent_a<>beast),
    CHECK(parent_b IS NULL OR parent_b<>beast),
    CHECK(parent_a IS NULL OR parent_b IS NULL OR parent_a<>parent_b)
);
CREATE INDEX bp_by_gen ON beast_pedigrees(generation,aptitude_score DESC);
"""


@dataclass(frozen=True)
class PedigreeInfo:
    """Compact summary of a spirit beast's lineage and aptitude."""
    generation: int
    aptitude: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_pedigrees(db, year, seed):
    if not _has_table(db, 'spirit_beasts'):
        return
    untracked = db.execute(
        '''SELECT b.id,b.species,b.awakened FROM spirit_beasts b
           WHERE NOT EXISTS (SELECT 1 FROM beast_pedigrees bp WHERE bp.beast=b.id)
           ORDER BY b.awakened,b.id LIMIT 16'''
    ).fetchall()
    for bid, species, awakened in untracked:
        rng = rng_for(seed, 'beast-pedigree', bid, year)
        elders = db.execute(
            '''SELECT b.id,bp.generation,bp.aptitude_score
               FROM spirit_beasts b
               JOIN beast_pedigrees bp ON bp.beast=b.id
               WHERE b.species=? AND b.id<>? AND b.awakened<=?
               ORDER BY b.awakened,b.id LIMIT 2''',
            (species, bid, awakened),
        ).fetchall()
        if len(elders) >= 2:
            p_a, g_a, a_a = elders[0]
            p_b, g_b, a_b = elders[1]
            gen = max(g_a, g_b) + 1
            apt = max(1, min(100, (a_a + a_b) // 2 + rng.randrange(15) - 7))
        elif len(elders) == 1:
            p_a, g_a, a_a = elders[0]
            p_b = None
            gen = g_a + 1
            apt = max(1, min(100, a_a + rng.randrange(17) - 8))
        else:
            p_a = None
            p_b = None
            gen = 1
            apt = 35 + rng.randrange(46)
        db.execute(
            '''INSERT OR IGNORE INTO beast_pedigrees
               (beast,parent_a,parent_b,generation,aptitude_score,recorded_year)
               VALUES(?,?,?,?,?,?)''',
            (bid, p_a, p_b, gen, apt, year),
        )


def step(world, year):
    if not rules.get(world.db, 'beast-lineages-enabled'):
        return
    _step_pedigrees(world.db, year, world.seed)


def inspect(db, page=1):
    """Display spirit-beast breeding pedigrees, generations, and aptitudes."""
    for bid, pa, pb, gen, apt, yr in page_rows(
        db,
        '''SELECT beast,parent_a,parent_b,generation,aptitude_score,recorded_year
           FROM beast_pedigrees ORDER BY generation DESC,aptitude_score DESC,beast''',
        (),
        page,
    ):
        parents = f'{pa or "-"}/{pb or "-"}'
        print(f'Beast #{bid} | gen {gen} | parents {parents} | apt {apt}/100 (yr {yr})')
