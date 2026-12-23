"""Artisan workshop throughput, queue backlog, and furnace safety audits.

Implements Sections 021, 058, and 107 of the Mandate of Eternity specification:
- Logs `workshop_audit_logs` tracking integer throughput index (`0..100`) and
  workshop condition (`productive`, `backlogged`, `halted`).
- Responds directly to `smelting_batches` slag-heavy runs and
  `timber_grove_logs` overcut shortages.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE workshop_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    master INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    throughput_pct INTEGER NOT NULL CHECK(throughput_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('productive','backlogged','halted'))
);
CREATE INDEX ws_al_by_site_yr ON workshop_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class WorkshopAuditEntry:
    """Compact summary of an artisan workshop throughput audit."""
    throughput_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_workshop_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_smelt = _has_table(db, 'smelting_batches')
    has_timber = _has_table(db, 'timber_grove_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'workshop-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        mst = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not mst:
            continue
        pid = mst[0]
        slag = bool(
            has_smelt
            and db.execute(
                "SELECT 1 FROM smelting_batches WHERE settlement=? AND grade='slag_heavy' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        overcut = bool(
            has_timber
            and db.execute(
                "SELECT 1 FROM timber_grove_logs WHERE settlement=? AND canopy_status='overcut' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if slag else 0) + (18 if overcut else 0)
        thru = max(5, min(100, 92 - rng.randrange(24) - penalty))
        if thru >= 68:
            status = 'productive'
        elif thru >= 40:
            status = 'backlogged'
        else:
            status = 'halted'
        db.execute(
            '''INSERT INTO workshop_audit_logs(settlement,master,year,throughput_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, thru, status),
        )


def step(world, year):
    if not rules.get(world.db, 'workshop-audits-enabled'):
        return
    _step_workshop_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display artisan workshop throughput and backlog audits."""
    for wid, site_id, pid, yr, thru, status in page_rows(
        db,
        '''SELECT id,settlement,master,year,throughput_pct,status
           FROM workshop_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'WorkshopAudit #{wid} | site #{site_id} master #{pid} yr {yr} | '
            f'throughput={thru}% ({status})'
        )
