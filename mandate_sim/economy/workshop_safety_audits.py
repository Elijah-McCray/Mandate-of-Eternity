"""Artisan workshop furnace safety and hazard compliance audits.

Implements Sections 021, 058, and 107 of the Mandate of Eternity specification:
- Logs `workshop_safety_audits` recording integer safety percentage (`0..100`)
  and floor standing (`safe`, `caution`, `hazardous`).
- Responds directly to `workshop_audit_logs` throughput stress and
  `smelting_batches` slag-heavy furnace runs.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE workshop_safety_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    inspector INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    safety_pct INTEGER NOT NULL CHECK(safety_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('safe','caution','hazardous'))
);
CREATE INDEX workshop_safety_audits_by_site_yr ON workshop_safety_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class WorkshopSafetyAuditEntry:
    """Compact summary of an artisan workshop safety audit."""
    safety_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_workshop_safety(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_wk = _has_table(db, 'workshop_audit_logs')
    has_sm = _has_table(db, 'smelting_batches')
    for (site_id,) in sites:
        rng = rng_for(seed, 'ws-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        insp = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not insp:
            continue
        pid = insp[0]
        wk_bad = bool(
            has_wk
            and db.execute(
                'SELECT 1 FROM workshop_audit_logs WHERE settlement=? AND throughput_pct<50 AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        slag = bool(
            has_sm
            and db.execute(
                "SELECT 1 FROM smelting_batches WHERE settlement=? AND grade='slag_heavy' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if wk_bad else 0) + (20 if slag else 0)
        saf = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if saf >= 68:
            status = 'safe'
        elif saf >= 42:
            status = 'caution'
        else:
            status = 'hazardous'
        db.execute(
            '''INSERT INTO workshop_safety_audits
               (settlement,inspector,year,safety_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, saf, status),
        )


def step(world, year):
    if not rules.get(world.db, 'workshop-safety-audits-enabled'):
        return
    _step_workshop_safety(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, saf, status in page_rows(
        db,
        '''SELECT id,settlement,inspector,year,safety_pct,status
           FROM workshop_safety_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'WorkshopSafety #{aid} site #{site} inspector #{pid} yr {yr} '
            f'[{status}] | safety {saf}%'
        )
