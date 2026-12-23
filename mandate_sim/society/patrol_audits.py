"""Night patrol coverage and perimeter watch readiness audits.

Implements Sections 028, 059, and 076 of the Mandate of Eternity specification:
- Logs `patrol_audit_logs` recording integer coverage percentage (`0..100`)
  and readiness standing (`vigilant`, `thin`, `lapsed`).
- Responds directly to `night_patrol_logs` incident spikes and `watch_alarms`
  high-severity alerts.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE patrol_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    captain INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    coverage_pct INTEGER NOT NULL CHECK(coverage_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('vigilant','thin','lapsed'))
);
CREATE INDEX pt_al_by_site_yr ON patrol_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class PatrolAuditEntry:
    """Compact summary of a night-patrol readiness audit."""
    coverage_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_patrol_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_patrol = _has_table(db, 'night_patrol_logs')
    has_alarm = _has_table(db, 'watch_alarms')
    for (site_id,) in sites:
        rng = rng_for(seed, 'patrol-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        cap = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not cap:
            continue
        pid = cap[0]
        inc = 0
        if has_patrol:
            inc = db.execute(
                'SELECT coalesce(sum(incidents),0) FROM night_patrol_logs WHERE settlement=? AND year=?',
                (site_id, year),
            ).fetchone()[0]
        high_alarm = bool(
            has_alarm
            and db.execute(
                'SELECT 1 FROM watch_alarms WHERE settlement=? AND severity>=4 AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = min(24, inc * 5) + (18 if high_alarm else 0)
        cov = max(5, min(100, 92 - rng.randrange(22) - penalty))
        if cov >= 68:
            status = 'vigilant'
        elif cov >= 42:
            status = 'thin'
        else:
            status = 'lapsed'
        db.execute(
            '''INSERT INTO patrol_audit_logs
               (settlement,captain,year,coverage_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, cov, status),
        )


def step(world, year):
    if not rules.get(world.db, 'patrol-audits-enabled'):
        return
    _step_patrol_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, cov, status in page_rows(
        db,
        '''SELECT id,settlement,captain,year,coverage_pct,status
           FROM patrol_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'PatrolAudit #{aid} site #{site} captain #{pid} yr {yr} '
            f'[{status}] | coverage {cov}%'
        )
