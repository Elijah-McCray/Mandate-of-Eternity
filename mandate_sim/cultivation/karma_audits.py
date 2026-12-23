"""Dated personal karma observations based on existing deed and recognition ledgers."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE karma_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    cultivator INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    burden_score INTEGER NOT NULL CHECK(burden_score BETWEEN 0 AND 100),
    standing TEXT NOT NULL CHECK(standing IN ('clear','burdened','severed'))
);
CREATE INDEX ka_al_by_site_yr ON karma_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class KarmaAuditEntry:
    """Compact summary of a karma and oath compliance audit."""
    burden_score: int
    standing: str


def _step_karma_audits(db, year, seed):
    """Use personal karmic balance; another person's oath cannot condemn a town."""
    for (site_id,) in db.execute('SELECT id FROM settlements ORDER BY id').fetchall():
        if rng_for(seed,'karma-audit',site_id,year).randrange(100)>=22:
            continue
        row=db.execute("""SELECT p.id,coalesce(b.net,k.net_karma)
            FROM people p LEFT JOIN karma_balances b ON b.person=p.id
            LEFT JOIN karma_accounts k ON k.person=p.id
            WHERE p.home=? AND p.death IS NULL AND p.birth<=?
            AND coalesce(b.net,k.net_karma) IS NOT NULL
            AND NOT EXISTS(SELECT 1 FROM karma_audit_logs a WHERE a.cultivator=p.id AND a.year=?)
            ORDER BY coalesce((SELECT max(a.year) FROM karma_audit_logs a WHERE a.cultivator=p.id),-1),p.id LIMIT 1""",
            (site_id,year-16,year)).fetchone()
        if not row:
            continue
        pid,net=row
        burden=min(100,max(0,-net))
        standing='clear' if burden<=32 else 'burdened' if burden<=66 else 'severed'
        db.execute("""INSERT INTO karma_audit_logs(settlement,cultivator,year,burden_score,standing)
            VALUES(?,?,?,?,?)""",(site_id,pid,year,burden,standing))


def step(world, year):
    if not rules.get(world.db, 'karma-audits-enabled'):
        return
    _step_karma_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display karma and spiritual-oath compliance audits."""
    for kid, site_id, pid, yr, burden, standing in page_rows(
        db,
        '''SELECT id,settlement,cultivator,year,burden_score,standing
           FROM karma_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'KarmaAudit #{kid} | site #{site_id} cult #{pid} yr {yr} | '
            f'burden={burden} ({standing})'
        )
