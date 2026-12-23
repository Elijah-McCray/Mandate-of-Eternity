"""Ore-mine structural safety and seam yield audits.

Implements Sections 020, 023, and 052 of the Mandate of Eternity specification:
- Logs `mine_audit_logs` recording integer safety percentage (`0..100`) and
  shaft standing (`sound`, `strained`, `collapsed`).
- Responds directly to `quarry_audit_logs` unstable readings and
  `pollution_audit_logs` critical contamination.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE mine_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    inspector INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    safety_pct INTEGER NOT NULL CHECK(safety_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('sound','strained','collapsed'))
);
CREATE INDEX mn_al_by_site_yr ON mine_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class MineAuditEntry:
    """Compact summary of an ore-mine structural safety audit."""
    safety_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_mine_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_quarry = _has_table(db, 'quarry_audit_logs')
    has_poll = _has_table(db, 'pollution_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'mine-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        inspector = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('miner')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not inspector:
            continue
        pid = inspector[0]
        q_bad = bool(
            has_quarry
            and db.execute(
                "SELECT 1 FROM quarry_audit_logs WHERE settlement=? AND status='unstable' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        p_bad = bool(
            has_poll
            and db.execute(
                "SELECT 1 FROM pollution_audit_logs WHERE settlement=? AND status='critical' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if q_bad else 0) + (20 if p_bad else 0)
        safety = max(5, min(100, 88 - rng.randrange(24) - penalty))
        if safety >= 68:
            status = 'sound'
        elif safety >= 42:
            status = 'strained'
        else:
            status = 'collapsed'
        db.execute(
            '''INSERT INTO mine_audit_logs
               (settlement,inspector,year,safety_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, safety, status),
        )


def step(world, year):
    if not rules.get(world.db, 'mine-audits-enabled'):
        return
    _step_mine_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, saf, status in page_rows(
        db,
        '''SELECT id,settlement,inspector,year,safety_pct,status
           FROM mine_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Mine #{aid} site #{site} inspector #{pid} yr {yr} '
            f'[{status}] | safety {saf}%'
        )
