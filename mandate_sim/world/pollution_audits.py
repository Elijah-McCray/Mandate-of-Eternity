"""Ecological pollution remediation verification audits and toxicity ratings.

Implements Sections 023 and 090 of the Mandate of Eternity specification:
- Logs `pollution_audit_logs` recording integer cleanliness index (`0..100`)
  and remediation status (`remediated`, `lingering`, `critical`).
- Responds directly to `ecological_pollution_sites` critical load and
  `soil_audit_logs` blighted farmland.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE pollution_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    inspector INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    cleanliness_pct INTEGER NOT NULL CHECK(cleanliness_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('remediated','lingering','critical'))
);
CREATE INDEX po_al_by_site_yr ON pollution_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class PollutionAuditEntry:
    """Compact summary of an ecological pollution remediation audit."""
    cleanliness_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_pollution_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_poll = _has_table(db, 'ecological_pollution_sites')
    has_soil = _has_table(db, 'soil_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'poll-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        insp = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not insp:
            continue
        pid = insp[0]
        crit = bool(
            has_poll
            and db.execute(
                "SELECT 1 FROM ecological_pollution_sites WHERE settlement=? AND status='critical' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        blight = bool(
            has_soil
            and db.execute(
                "SELECT 1 FROM soil_audit_logs WHERE settlement=? AND status='blighted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (26 if crit else 0) + (20 if blight else 0)
        clean = max(5, min(100, 92 - rng.randrange(22) - penalty))
        if clean >= 68:
            status = 'remediated'
        elif clean >= 42:
            status = 'lingering'
        else:
            status = 'critical'
        db.execute(
            '''INSERT INTO pollution_audit_logs(settlement,inspector,year,cleanliness_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, clean, status),
        )


def step(world, year):
    if not rules.get(world.db, 'pollution-audits-enabled'):
        return
    _step_pollution_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display ecological pollution remediation audits."""
    for pid_row, site_id, pid, yr, clean, status in page_rows(
        db,
        '''SELECT id,settlement,inspector,year,cleanliness_pct,status
           FROM pollution_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'PollutionAudit #{pid_row} | site #{site_id} insp #{pid} yr {yr} | '
            f'clean={clean}% ({status})'
        )
