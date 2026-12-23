"""Timber stewardship and canopy regeneration audits.

Implements Sections 023, 054, and 090 of the Mandate of Eternity specification:
- Logs `timber_audit_logs` recording integer canopy health percentage (`0..100`)
  and forest standing (`thriving`, `thinning`, `depleted`).
- Responds directly to `timber_grove_logs` overcut status and
  `drought_ration_logs` active rationing stress.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE timber_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    forester INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    canopy_pct INTEGER NOT NULL CHECK(canopy_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('thriving','thinning','depleted'))
);
CREATE INDEX tm_al_by_site_yr ON timber_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TimberAuditEntry:
    """Compact summary of a forest canopy stewardship audit."""
    canopy_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_timber_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_grove = _has_table(db, 'timber_grove_logs')
    has_dr = _has_table(db, 'drought_ration_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'timber-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        forester = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('farmer')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not forester:
            continue
        pid = forester[0]
        overcut = bool(
            has_grove
            and db.execute(
                "SELECT 1 FROM timber_grove_logs WHERE settlement=? AND canopy_status='overcut' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        drought = bool(
            has_dr
            and db.execute(
                "SELECT 1 FROM drought_ration_logs WHERE settlement=? AND status='active' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if overcut else 0) + (18 if drought else 0)
        canopy = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if canopy >= 68:
            status = 'thriving'
        elif canopy >= 42:
            status = 'thinning'
        else:
            status = 'depleted'
        db.execute(
            '''INSERT INTO timber_audit_logs
               (settlement,forester,year,canopy_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, canopy, status),
        )


def step(world, year):
    if not rules.get(world.db, 'timber-audits-enabled'):
        return
    _step_timber_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, can, status in page_rows(
        db,
        '''SELECT id,settlement,forester,year,canopy_pct,status
           FROM timber_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'TimberAudit #{aid} site #{site} forester #{pid} yr {yr} '
            f'[{status}] | canopy {can}%'
        )
