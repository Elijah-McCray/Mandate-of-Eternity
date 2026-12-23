"""Observational furnace-trial results of actual alchemy batches and their recorded quality profiles."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE pill_trials(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    alchemist INTEGER NOT NULL REFERENCES people(id),
    batch_id INTEGER,
    year INTEGER NOT NULL,
    yield_count INTEGER NOT NULL CHECK(yield_count>=0),
    impurity_pct INTEGER NOT NULL CHECK(impurity_pct BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('breakthrough','stable_yield','scorched'))
);
CREATE INDEX pt_by_site_yr ON pill_trials(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class PillTrialEntry:
    """Compact summary of an experimental alchemy trial."""
    yield_count: int
    impurity_pct: int
    outcome: str


def _step_trials(db,year,seed):
    """Evaluate a real completed batch once; no extra pills are materialized."""
    for (site_id,) in db.execute('SELECT id FROM settlements ORDER BY id').fetchall():
        if rng_for(seed,'pill-trial',site_id,year).randrange(100)>=24:
            continue
        row=db.execute("""SELECT b.id,b.brewer,b.produced,p.purity_pct,p.toxicity_pct,p.grade
            FROM alchemy_batches b JOIN alchemy_batch_profiles p ON p.batch=b.id
            JOIN people a ON a.id=b.brewer
            WHERE b.settlement=? AND b.made BETWEEN ? AND ? AND a.death IS NULL AND a.home=?
            AND NOT EXISTS(SELECT 1 FROM pill_trials t WHERE t.batch_id=b.id)
            ORDER BY b.made,b.id LIMIT 1""",(site_id,year-1,year,site_id)).fetchone()
        if not row:
            continue
        batch,pid,produced,purity,toxicity,grade=row
        impurity=max(100-purity,toxicity)
        outcome='scorched' if not produced or grade=='ruined' else 'breakthrough' if grade=='masterwork' and impurity<=18 else 'stable_yield'
        db.execute("""INSERT INTO pill_trials(settlement,alchemist,batch_id,year,yield_count,impurity_pct,outcome)
            VALUES(?,?,?,?,?,?,?)""",(site_id,pid,batch,year,produced,impurity,outcome))


def step(world, year):
    if not rules.get(world.db, 'alchemy-trials-enabled'):
        return
    _step_trials(world.db, year, world.seed)


def inspect(db, page=1):
    """Display experimental alchemy furnace trials and impurity metrics."""
    for tid, site_id, pid, bid, yr, ycnt, imp, out in page_rows(
        db,
        '''SELECT id,settlement,alchemist,batch_id,year,yield_count,impurity_pct,outcome
           FROM pill_trials ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        ref = f'batch #{bid}' if bid is not None else 'open furnace'
        print(
            f'PillTrial #{tid} | site #{site_id} alchemist #{pid} yr {yr} | '
            f'{ref} yield={ycnt} imp={imp}% ({out})'
        )
