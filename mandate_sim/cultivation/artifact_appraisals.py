"""Artifact provenance appraisals, flaw audits, and valuation ledgers.

Implements Sections 022, 056, and 098 of the Mandate of Eternity specification:
- Logs `artifact_provenance_appraisals` recording formal inspections of spiritual tools
  and relics (`authentic`, `flawed`, `counterfeit`).
- Tracks integer flaw count and appraised value adjusted by appraiser
  comprehension.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE artifact_provenance_appraisals(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    appraiser INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    item_kind TEXT NOT NULL CHECK(item_kind IN ('blade','mirror','censer','bell','ring')),
    flaw_count INTEGER NOT NULL CHECK(flaw_count>=0),
    appraised_value INTEGER NOT NULL CHECK(appraised_value>=0),
    verdict TEXT NOT NULL CHECK(verdict IN ('authentic','flawed','counterfeit'))
);
CREATE INDEX aa_by_site_yr ON artifact_provenance_appraisals(settlement,year DESC,id DESC);
"""

ITEMS = ('blade', 'mirror', 'censer', 'bell', 'ring')


@dataclass(frozen=True)
class AppraisalSummary:
    """Compact summary of an artifact appraisal inspection."""
    item_kind: str
    verdict: str
    appraised_value: int


def _step_appraisals(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    for (site_id,) in sites:
        rng = rng_for(seed, 'artifact-appraisal', site_id, year)
        if rng.randrange(100) >= 25:
            continue
        app = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not app:
            continue
        pid, comp = app
        item = ITEMS[rng.randrange(len(ITEMS))]
        roll = rng.randrange(100) + min(14, comp // 6)
        if roll >= 58:
            verdict = 'authentic'
            flaws = 0
            val = 45 + rng.randrange(70)
        elif roll >= 24:
            verdict = 'flawed'
            flaws = 1 + rng.randrange(4)
            val = 12 + rng.randrange(28)
        else:
            verdict = 'counterfeit'
            flaws = 2 + rng.randrange(5)
            val = 0
        db.execute(
            '''INSERT INTO artifact_provenance_appraisals(settlement,appraiser,year,item_kind,flaw_count,appraised_value,verdict)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, pid, year, item, flaws, val, verdict),
        )


def step(world, year):
    if not rules.get(world.db, 'artifact-appraisals-enabled'):
        return
    _step_appraisals(world.db, year, world.seed)


def inspect(db, page=1):
    """Display artifact provenance appraisals and valuation verdicts."""
    for aid, site_id, pid, yr, item, flaws, val, verdict in page_rows(
        db,
        '''SELECT id,settlement,appraiser,year,item_kind,flaw_count,appraised_value,verdict
           FROM artifact_provenance_appraisals ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Appraisal #{aid} | site #{site_id} appraiser #{pid} yr {yr} | '
            f'{item} flaws={flaws} val={val} ({verdict})'
        )
