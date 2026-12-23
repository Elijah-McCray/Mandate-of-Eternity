"""Dated observations of actual bloodline expressions and inherited marks."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE bloodline_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    carrier INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    vitality_pct INTEGER NOT NULL CHECK(vitality_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('potent','dormant','atrophied'))
);
CREATE INDEX bl_al_by_site_yr ON bloodline_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class BloodlineAuditEntry:
    """Compact summary of a bloodline vitality audit."""
    vitality_pct: int
    status: str


def _step_bloodline_audits(db, year, seed):
    """Observe recorded bloodline expressions or inherited marks, not invented lineages."""
    for (site_id,) in db.execute('SELECT id FROM settlements ORDER BY id').fetchall():
        if rng_for(seed,'bl-audit',site_id,year).randrange(100)>=22:
            continue
        row=db.execute("""SELECT p.id,e.purity_pct,e.status,
            (SELECT max(m.intensity) FROM bloodline_marks m WHERE m.person=p.id),
            EXISTS(SELECT 1 FROM bloodline_marks m WHERE m.person=p.id AND m.awakened IS NOT NULL AND m.awakened<=?)
            FROM people p LEFT JOIN bloodline_expressions e ON e.person=p.id
            WHERE p.home=? AND p.death IS NULL AND p.birth<=?
            AND (e.person IS NOT NULL OR EXISTS(SELECT 1 FROM bloodline_marks m WHERE m.person=p.id))
            AND NOT EXISTS(SELECT 1 FROM bloodline_audit_logs a WHERE a.carrier=p.id AND a.year=?)
            ORDER BY coalesce((SELECT max(a.year) FROM bloodline_audit_logs a WHERE a.carrier=p.id),-1),p.id LIMIT 1""",
            (year,site_id,year-16,year)).fetchone()
        if not row:
            continue
        pid,purity,expression,intensity,awakened=row
        vitality=purity if purity is not None else intensity
        if expression=='faded':
            status='atrophied'
        elif expression=='awakened' or (expression is None and awakened):
            status='potent'
        else:
            status='dormant'
        db.execute("""INSERT INTO bloodline_audit_logs(settlement,carrier,year,vitality_pct,status)
            VALUES(?,?,?,?,?)""",(site_id,pid,year,vitality,status))


def step(world, year):
    if not rules.get(world.db, 'bloodline-audits-enabled'):
        return
    _step_bloodline_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, vit, status in page_rows(
        db,
        '''SELECT id,settlement,carrier,year,vitality_pct,status
           FROM bloodline_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Bloodline #{aid} site #{site} carrier #{pid} yr {yr} '
            f'[{status}] | vitality {vit}%'
        )
