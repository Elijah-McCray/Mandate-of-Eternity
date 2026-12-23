"""Dated observations of actual practitioner foundation strain and structural integrity."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE foundation_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    cultivator INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    stability_pct INTEGER NOT NULL CHECK(stability_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('solid','flawed','fractured'))
);
CREATE INDEX fn_al_by_site_yr ON foundation_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class FoundationAuditEntry:
    """Compact summary of a cultivator foundation integrity audit."""
    stability_pct: int
    status: str


def _step_foundation_audits(db, year, seed):
    """Sample the least recently observed actual foundation in each settlement."""
    for (site_id,) in db.execute('SELECT id FROM settlements ORDER BY id').fetchall():
        if rng_for(seed, 'found-audit', site_id, year).randrange(100) >= 22:
            continue
        row = db.execute("""SELECT p.id,f.quality,f.strain,s.integrity
            FROM people p JOIN cultivation_foundations f ON f.person=p.id
            LEFT JOIN foundation_structures s ON s.person=p.id
            WHERE p.home=? AND p.death IS NULL AND p.birth<=?
            AND NOT EXISTS(SELECT 1 FROM foundation_audit_logs a WHERE a.cultivator=p.id AND a.year=?)
            ORDER BY coalesce((SELECT max(a.year) FROM foundation_audit_logs a WHERE a.cultivator=p.id),-1),p.id LIMIT 1""",
            (site_id, year-16, year)).fetchone()
        if not row:
            continue
        pid,quality,strain,integrity=row
        stability=min(100-strain, integrity if integrity is not None else quality)
        status='solid' if stability>=68 else 'flawed' if stability>=42 else 'fractured'
        db.execute("""INSERT INTO foundation_audit_logs(settlement,cultivator,year,stability_pct,status)
            VALUES(?,?,?,?,?)""",(site_id,pid,year,stability,status))


def step(world, year):
    if not rules.get(world.db, 'foundation-audits-enabled'):
        return
    _step_foundation_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display cultivator foundation integrity audits."""
    for fid, site_id, pid, yr, stab, status in page_rows(
        db,
        '''SELECT id,settlement,cultivator,year,stability_pct,status
           FROM foundation_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'FoundationAudit #{fid} | site #{site_id} cult #{pid} yr {yr} | '
            f'stability={stab}% ({status})'
        )
