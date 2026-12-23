"""Local detention lockup audits tracking custody capacity and breach incidents.

Implements Sections 028, 059, and 076 of the Mandate of Eternity specification:
- Logs `prison_audit_logs` recording integer occupancy percentage (`0..100`)
  and lockup status (`secure`, `crowded`, `breached`).
- Responds directly to `night_patrol_logs` incidents and `watch_alarms`
  escalations.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE prison_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    jailer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    occupancy_pct INTEGER NOT NULL CHECK(occupancy_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('secure','crowded','breached'))
);
CREATE INDEX pr_al_by_site_yr ON prison_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class PrisonAuditEntry:
    """Compact summary of a local detention lockup audit."""
    occupancy_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_prison_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_pat = _has_table(db, 'night_patrol_logs')
    has_alm = _has_table(db, 'watch_alarms')
    for (site_id,) in sites:
        rng = rng_for(seed, 'prison-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        jailer = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not jailer:
            continue
        pid = jailer[0]
        inc = bool(
            has_pat
            and db.execute(
                "SELECT 1 FROM night_patrol_logs WHERE settlement=? AND status='incident' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        esc = bool(
            has_alm
            and db.execute(
                "SELECT 1 FROM watch_alarms WHERE settlement=? AND year=? AND outcome='escalated' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        occ = min(100, 28 + rng.randrange(36) + (24 if inc else 0) + (18 if esc else 0))
        if occ >= 86 or (esc and rng.randrange(100) < 30):
            status = 'breached' if esc and rng.randrange(100) < 42 else 'crowded'
        elif occ >= 62:
            status = 'crowded'
        else:
            status = 'secure'
        db.execute(
            '''INSERT INTO prison_audit_logs(settlement,jailer,year,occupancy_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, occ, status),
        )


def step(world, year):
    if not rules.get(world.db, 'prison-audits-enabled'):
        return
    _step_prison_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display local detention lockup audits."""
    for aid, site_id, pid, yr, occ, status in page_rows(
        db,
        '''SELECT id,settlement,jailer,year,occupancy_pct,status
           FROM prison_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'PrisonAudit #{aid} | site #{site_id} jailer #{pid} yr {yr} | '
            f'occ={occ}% ({status})'
        )
