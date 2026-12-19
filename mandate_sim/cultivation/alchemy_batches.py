"""Quality metadata for the canonical finite alchemy-batch ledger.

The scheduled alchemy system owns ``alchemy_batches``. This companion feature
extends that stock rather than creating an incompatible second batch table.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE alchemy_batch_profiles(
    batch INTEGER PRIMARY KEY REFERENCES alchemy_batches(id),
    pill_kind TEXT NOT NULL CHECK(pill_kind IN ('qi_gathering','foundation_aid','meridian_calm','detox','longevity')),
    purity_pct INTEGER NOT NULL CHECK(purity_pct BETWEEN 0 AND 100),
    toxicity_pct INTEGER NOT NULL CHECK(toxicity_pct BETWEEN 0 AND 100),
    grade TEXT NOT NULL CHECK(grade IN ('masterwork','standard','flawed','ruined')),
    assessed_year INTEGER NOT NULL,
    assessment_basis TEXT NOT NULL CHECK(assessment_basis IN ('recorded','reconstructed'))
);
CREATE INDEX abp_by_kind_grade ON alchemy_batch_profiles(pill_kind,grade,assessed_year DESC);
"""


@dataclass(frozen=True)
class BrewResult:
    grade: str
    purity: int


def _kind(formula):
    text = formula.lower()
    if 'root' in text:
        return 'foundation_aid'
    if 'meridian' in text:
        return 'meridian_calm'
    if 'weathered' in text:
        return 'longevity'
    return 'qi_gathering'


def _profile(quality):
    purity = max(5, min(100, quality))
    toxicity = max(0, min(90, (100 - purity) // 2))
    grade = 'masterwork' if purity >= 85 else ('standard' if purity >= 55 else ('flawed' if purity >= 30 else 'ruined'))
    return purity, toxicity, grade


def step(world, year):
    """Attach profiles to real brewed batches without changing their stock."""
    if not rules.get(world.db, 'alchemy-batches-enabled'):
        return
    rows = world.db.execute(
        '''SELECT id,formula,quality,made FROM alchemy_batches
           WHERE made<=? AND NOT EXISTS(
             SELECT 1 FROM alchemy_batch_profiles p WHERE p.batch=alchemy_batches.id
           ) ORDER BY id''', (year,)
    ).fetchall()
    for batch, formula, quality, made in rows:
        purity, toxicity, grade = _profile(quality)
        world.db.execute(
            '''INSERT INTO alchemy_batch_profiles
               (batch,pill_kind,purity_pct,toxicity_pct,grade,assessed_year,assessment_basis)
               VALUES(?,?,?,?,?,?,?)''',
            (batch, _kind(formula), purity, toxicity, grade, year,
             'recorded' if made == year else 'reconstructed'),
        )


def inspect(db, page=1):
    """Display actual batch stock with derived quality metadata."""
    for bid, formula, quality, remaining, produced, kind, purity, toxicity, grade in page_rows(
        db,
        '''SELECT b.id,b.formula,b.quality,b.remaining,b.produced,p.pill_kind,
                  p.purity_pct,p.toxicity_pct,p.grade
           FROM alchemy_batches b JOIN alchemy_batch_profiles p ON p.batch=b.id
           ORDER BY b.made DESC,b.id DESC''', (), page,
    ):
        print(f'Batch #{bid} | {formula} ({kind}, {grade}) | quality {quality} | '
              f'purity {purity}% toxicity {toxicity}% | stock {remaining}/{produced}')
