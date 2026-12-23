"""River dock piling, mooring safety, and silt-clearance readiness audits.

Implements Sections 026, 027, and 052 of the Mandate of Eternity specification:
- Logs `dock_audit_logs` recording integer berth readiness (`0..100`) and
  operating status (`operational`, `restricted`, `closed`).
- Responds directly to `canal_dredging_logs` silting and `ferry_crossings`
  suspensions.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE dock_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    harbormaster INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    readiness_pct INTEGER NOT NULL CHECK(readiness_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('operational','restricted','closed'))
);
CREATE INDEX dk_al_by_site_yr ON dock_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class DockAuditEntry:
    """Compact summary of a river dock readiness audit."""
    readiness_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_dock_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_canal = _has_table(db, 'canal_dredging_logs')
    has_ferry = _has_table(db, 'ferry_crossings')
    for (site_id,) in sites:
        rng = rng_for(seed, 'dock-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        hm = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('merchant')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not hm:
            continue
        pid = hm[0]
        silted = bool(
            has_canal
            and db.execute(
                "SELECT 1 FROM canal_dredging_logs WHERE settlement=? AND status='silted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        susp = bool(
            has_ferry
            and db.execute(
                "SELECT 1 FROM ferry_crossings WHERE settlement=? AND status='suspended' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if silted else 0) + (24 if susp else 0)
        ready = max(5, min(100, 92 - rng.randrange(22) - penalty))
        if ready >= 68:
            status = 'operational'
        elif ready >= 42:
            status = 'restricted'
        else:
            status = 'closed'
        db.execute(
            '''INSERT INTO dock_audit_logs(settlement,harbormaster,year,readiness_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, ready, status),
        )


def step(world, year):
    if not rules.get(world.db, 'dock-audits-enabled'):
        return
    _step_dock_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display river dock piling and mooring readiness audits."""
    for did, site_id, pid, yr, ready, status in page_rows(
        db,
        '''SELECT id,settlement,harbormaster,year,readiness_pct,status
           FROM dock_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'DockAudit #{did} | site #{site_id} master #{pid} yr {yr} | '
            f'readiness={ready}% ({status})'
        )
