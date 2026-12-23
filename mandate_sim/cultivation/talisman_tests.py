"""Non-destructive condition inspections of actual local talisman charge batches."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE talisman_qa_tests(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    tester INTEGER NOT NULL REFERENCES people(id),
    batch_id INTEGER,
    year INTEGER NOT NULL,
    stability_pct INTEGER NOT NULL CHECK(stability_pct BETWEEN 1 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('stable','overcharged','dud'))
);
CREATE INDEX tqt_by_site_yr ON talisman_qa_tests(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TalismanTestResult:
    """Compact summary of a talisman QA discharge test."""
    stability_pct: int
    outcome: str


def _step_tests(db,year,seed):
    """Non-destructive inspection of a real active local charge batch."""
    for (site_id,) in db.execute('SELECT id FROM settlements ORDER BY id').fetchall():
        if rng_for(seed,'talisman-qa',site_id,year).randrange(100)>=25:
            continue
        batch=db.execute("""SELECT b.id,b.maker,b.potency,b.charges_left,b.charges_total
            FROM talisman_charge_batches b JOIN people p ON p.id=b.maker
            WHERE b.settlement=? AND b.crafted_year<=? AND b.expires_year>? AND b.charges_left>0
            AND b.status='active' AND p.home=? AND p.death IS NULL
            AND NOT EXISTS(SELECT 1 FROM talisman_qa_tests t WHERE t.batch_id=b.id AND t.year=?)
            ORDER BY coalesce((SELECT max(t.year) FROM talisman_qa_tests t WHERE t.batch_id=b.id),-1),b.id LIMIT 1""",
            (site_id,year,year,site_id,year)).fetchone()
        if not batch:
            continue
        batch_id,pid,potency,charges,total=batch
        # Charge reserve and potency are the observable condition proxies; an
        # inspection does not consume or create charges.
        stability=max(1,(potency+100*charges//total)//2)
        outcome='stable' if stability>=68 else 'dud'  # Overcharge requires a separate recorded overload event.
        db.execute("""INSERT INTO talisman_qa_tests(settlement,tester,batch_id,year,stability_pct,outcome)
            VALUES(?,?,?,?,?,?)""",(site_id,pid,batch_id,year,stability,outcome))


def step(world, year):
    if not rules.get(world.db, 'talisman-tests-enabled'):
        return
    _step_tests(world.db, year, world.seed)


def inspect(db, page=1):
    """Display talisman QA discharge tests and stability outcomes."""
    for tid, site_id, pid, bid, yr, stab, out in page_rows(
        db,
        '''SELECT id,settlement,tester,batch_id,year,stability_pct,outcome
           FROM talisman_qa_tests ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        ref = f'batch #{bid}' if bid is not None else 'loose talisman'
        print(
            f'TalismanQA #{tid} | site #{site_id} tester #{pid} yr {yr} | '
            f'{ref} stability={stab}% ({out})'
        )
