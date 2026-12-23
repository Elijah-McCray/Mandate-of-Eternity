"""Sect seclusion chamber safety and spirit-qi containment audits.

Implements Sections 048, 072, and 086 of the Mandate of Eternity specification:
- Logs `seclusion_audit_logs` recording integer safety percentage (`0..100`)
  and chamber standing (`tranquil`, `noisy`, `unsafe`).
- Responds directly to `formation_audit_logs` fractured arrays and
  `inner_world_audits` collapsing domains.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE seclusion_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    steward INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    safety_pct INTEGER NOT NULL CHECK(safety_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('tranquil','noisy','unsafe'))
);
CREATE INDEX sl_al_by_site_yr ON seclusion_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SeclusionAuditEntry:
    """Compact summary of a seclusion chamber safety audit."""
    safety_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_seclusion_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_fm = _has_table(db, 'formation_audit_logs')
    has_iw = _has_table(db, 'inner_world_audits')
    for (site_id,) in sites:
        rng = rng_for(seed, 'sec-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        st = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) AND (people.realm>0 OR EXISTS(SELECT 1 FROM path_practitioners p WHERE p.person=people.id)) ORDER BY realm DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not st:
            continue
        pid = st[0]
        fm_bad = bool(
            has_fm
            and db.execute(
                "SELECT 1 FROM formation_audit_logs WHERE settlement=? AND status='fractured' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        iw_bad = bool(
            has_iw
            and db.execute(
                "SELECT 1 FROM inner_world_audits WHERE settlement=? AND status='collapsing' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if fm_bad else 0) + (20 if iw_bad else 0)
        saf = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if saf >= 68:
            status = 'tranquil'
        elif saf >= 42:
            status = 'noisy'
        else:
            status = 'unsafe'
        db.execute(
            '''INSERT INTO seclusion_audit_logs
               (settlement,steward,year,safety_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, saf, status),
        )


def step(world, year):
    if not rules.get(world.db, 'seclusion-audits-enabled'):
        return
    _step_seclusion_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, saf, status in page_rows(
        db,
        '''SELECT id,settlement,steward,year,safety_pct,status
           FROM seclusion_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SeclusionAudit #{aid} site #{site} steward #{pid} yr {yr} '
            f'[{status}] | safety {saf}%'
        )
