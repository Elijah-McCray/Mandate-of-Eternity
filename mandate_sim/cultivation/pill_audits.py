"""Local medicinal-stock quality observations linked to actual unexpired alchemy batches."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE pill_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    inspector INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    potency_pct INTEGER NOT NULL CHECK(potency_pct BETWEEN 0 AND 100),
    verdict TEXT NOT NULL CHECK(verdict IN ('pure','subpotent','tainted'))
);
CREATE INDEX pal_by_site_yr ON pill_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class PillAuditEntry:
    """Compact summary of an apothecary pill-stock purity audit."""
    potency_pct: int
    verdict: str


def _step_pill_audits(db,year,seed):
    """Inspect finite, unexpired local stock and retain the exact batch reference."""
    for (site_id,) in db.execute('SELECT id FROM settlements ORDER BY id').fetchall():
        if rng_for(seed,'pill-audit',site_id,year).randrange(100)>=24:
            continue
        batch=db.execute("""SELECT b.id,b.quality,p.purity_pct,p.toxicity_pct,p.grade
            FROM alchemy_batches b JOIN alchemy_batch_profiles p ON p.batch=b.id
            WHERE b.settlement=? AND b.made<=? AND b.expires>? AND b.remaining>0
            AND NOT EXISTS(SELECT 1 FROM pill_audit_logs a WHERE a.batch=b.id AND a.year=?)
            ORDER BY coalesce((SELECT max(a.year) FROM pill_audit_logs a WHERE a.batch=b.id),-1),b.id LIMIT 1""",
            (site_id,year,year,year)).fetchone()
        if not batch:
            continue
        inspector=db.execute("""SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND p.birth<=? AND f.profession='healer'
            ORDER BY p.comprehension DESC,p.id LIMIT 1""",(site_id,year-16)).fetchone()
        if not inspector:
            continue
        batch_id,quality,purity,toxicity,grade=batch
        potency=min(quality,purity)
        verdict='tainted' if toxicity>=40 or grade=='ruined' else 'pure' if potency>=70 else 'subpotent'
        db.execute("""INSERT INTO pill_audit_logs(settlement,inspector,year,potency_pct,verdict,batch)
            VALUES(?,?,?,?,?,?)""",(site_id,inspector[0],year,potency,verdict,batch_id))


def step(world, year):
    if not rules.get(world.db, 'pill-audits-enabled'):
        return
    _step_pill_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display apothecary pill-stock purity audits."""
    for aid, site_id, pid, yr, pot, verdict, batch in page_rows(
        db,
        '''SELECT id,settlement,inspector,year,potency_pct,verdict,batch
           FROM pill_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'PillAudit #{aid} | site #{site_id} insp #{pid} yr {yr} | '
            f"potency={pot}% ({verdict}) | batch #{batch or '-'}"
        )
