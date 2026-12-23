"""Dated observations of existing inner-world reservoirs and active apertures."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE inner_world_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    cultivator INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    coherence_pct INTEGER NOT NULL CHECK(coherence_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('stable','rippling','collapsing'))
);
CREATE INDEX iw_al_by_site_yr ON inner_world_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class InnerWorldAuditEntry:
    """Compact summary of a cultivator inner-world stability audit."""
    coherence_pct: int
    status: str


def _step_inner_world_audits(db, year, seed):
    """Observe canonical reservoir stability, falling back to an active aperture."""
    for (site_id,) in db.execute('SELECT id FROM settlements ORDER BY id').fetchall():
        if rng_for(seed,'iw-audit',site_id,year).randrange(100)>=22:
            continue
        row=db.execute("""SELECT p.id,coalesce(w.stability,b.stability)
            FROM people p LEFT JOIN inner_worlds w ON w.person=p.id
            LEFT JOIN inner_world_apertures b ON b.owner=p.id AND b.status<>'remnant'
            WHERE p.home=? AND p.death IS NULL AND p.birth<=?
            AND coalesce(w.stability,b.stability) IS NOT NULL
            AND NOT EXISTS(SELECT 1 FROM inner_world_audits a WHERE a.cultivator=p.id AND a.year=?)
            ORDER BY coalesce((SELECT max(a.year) FROM inner_world_audits a WHERE a.cultivator=p.id),-1),p.id LIMIT 1""",
            (site_id,year-16,year)).fetchone()
        if not row:
            continue
        pid,coherence=row
        status='stable' if coherence>=68 else 'rippling' if coherence>=42 else 'collapsing'
        db.execute("""INSERT INTO inner_world_audits(settlement,cultivator,year,coherence_pct,status)
            VALUES(?,?,?,?,?)""",(site_id,pid,year,coherence,status))


def step(world, year):
    if not rules.get(world.db, 'inner-world-audits-enabled'):
        return
    _step_inner_world_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display inner-world aperture stability audits."""
    for iid, site_id, pid, yr, coh, status in page_rows(
        db,
        '''SELECT id,settlement,cultivator,year,coherence_pct,status
           FROM inner_world_audits ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'InnerWorldAudit #{iid} | site #{site_id} cult #{pid} yr {yr} | '
            f'coherence={coh}% ({status})'
        )
