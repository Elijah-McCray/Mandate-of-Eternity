"""Dated meridian-flow observations derived from persistent personal strain and blockages."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE meridian_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    cultivator INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    flow_pct INTEGER NOT NULL CHECK(flow_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('clear','strained','blocked'))
);
CREATE INDEX me_al_by_site_yr ON meridian_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class MeridianAuditEntry:
    """Compact summary of a meridian channel stability audit."""
    flow_pct: int
    status: str


def _step_meridian_audits(db, year, seed):
    """Record measured strain and blockages rather than a random local penalty."""
    for (site_id,) in db.execute('SELECT id FROM settlements ORDER BY id').fetchall():
        if rng_for(seed,'meridian-audit',site_id,year).randrange(100)>=22:
            continue
        row=db.execute("""SELECT p.id,m.strain_load,m.blockage_count,m.status
            FROM people p JOIN meridian_strain_records m ON m.person=p.id
            WHERE p.home=? AND p.death IS NULL AND p.birth<=?
            AND NOT EXISTS(SELECT 1 FROM meridian_audit_logs a WHERE a.cultivator=p.id AND a.year=?)
            ORDER BY coalesce((SELECT max(a.year) FROM meridian_audit_logs a WHERE a.cultivator=p.id),-1),p.id LIMIT 1""",
            (site_id,year-16,year)).fetchone()
        if not row:
            continue
        pid,strain,blockages,condition=row
        flow=max(0,100-strain-min(30,blockages*5))
        status='blocked' if condition in ('blocked','injured') or flow<42 else 'strained' if condition=='strained' or flow<68 else 'clear'
        db.execute("""INSERT INTO meridian_audit_logs(settlement,cultivator,year,flow_pct,status)
            VALUES(?,?,?,?,?)""",(site_id,pid,year,flow,status))


def step(world, year):
    if not rules.get(world.db, 'meridian-audits-enabled'):
        return
    _step_meridian_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display periodic meridian stability audits."""
    for mid, site_id, pid, yr, flow, status in page_rows(
        db,
        '''SELECT id,settlement,cultivator,year,flow_pct,status
           FROM meridian_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'MeridianAudit #{mid} | site #{site_id} cult #{pid} yr {yr} | '
            f'flow={flow}% ({status})'
        )
