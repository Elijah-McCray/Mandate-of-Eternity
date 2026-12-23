"""Local furnace safety observations tied to real furnace heat control and integrity."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE alchemy_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    alchemist INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    purity_pct INTEGER NOT NULL CHECK(purity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('prime','irregular','hazardous'))
);
CREATE INDEX al_al_by_site_yr ON alchemy_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class AlchemyAuditEntry:
    """Compact summary of an alchemy furnace safety and yield audit."""
    purity_pct: int
    status: str


def _step_alchemy_audits(db,year,seed):
    """Read actual furnace integrity and heat control rather than synthetic safety."""
    for (site_id,) in db.execute('SELECT id FROM settlements ORDER BY id').fetchall():
        if rng_for(seed,'alch-audit',site_id,year).randrange(100)>=22:
            continue
        furnace=db.execute("""SELECT f.id,f.heat_control,f.integrity,f.status,f.organization
            FROM pill_furnaces f WHERE f.settlement=? AND f.cast_year<=? AND f.status<>'retired'
            AND NOT EXISTS(SELECT 1 FROM alchemy_audit_logs a WHERE a.furnace=f.id AND a.year=?)
            ORDER BY coalesce((SELECT max(a.year) FROM alchemy_audit_logs a WHERE a.furnace=f.id),-1),f.id LIMIT 1""",
            (site_id,year,year)).fetchone()
        if not furnace:
            continue
        identity,heat,integrity,condition,org=furnace
        alchemist=db.execute("""SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND p.birth<=? AND f.profession IN ('healer','artisan')
            AND (? IS NULL OR EXISTS(SELECT 1 FROM memberships m WHERE m.person=p.id AND m.organization=?))
            ORDER BY p.comprehension DESC,p.id LIMIT 1""",(site_id,year-16,org,org)).fetchone()
        if not alchemist:
            continue
        purity=min(heat,integrity)
        status='hazardous' if condition=='cracked' or purity<42 else 'prime' if purity>=68 else 'irregular'
        db.execute("""INSERT INTO alchemy_audit_logs(settlement,alchemist,year,purity_pct,status,furnace)
            VALUES(?,?,?,?,?,?)""",(site_id,alchemist[0],year,purity,status,identity))


def step(world, year):
    if not rules.get(world.db, 'alchemy-audits-enabled'):
        return
    _step_alchemy_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, pur, status, source in page_rows(
        db,
        '''SELECT id,settlement,alchemist,year,purity_pct,status,furnace
           FROM alchemy_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'AlchemyAudit #{aid} site #{site} alchemist #{pid} yr {yr} '
            f"[{status}] | condition {pur}% | furnace #{source or '-'}"
        )
