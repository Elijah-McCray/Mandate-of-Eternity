"""Sect disciple morale, study retention, and attrition audits.

Implements Sections 025, 059, and 075 of the Mandate of Eternity specification:
- Logs `disciple_audit_logs` recording integer morale score (`0..100`) and
  cohort status (`cohesive`, `restless`, `attrition`).
- Responds directly to `alchemy_order_logs` cancellations and
  `karma_audit_logs` severed standing.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE disciple_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    elder INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    morale_pct INTEGER NOT NULL CHECK(morale_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('cohesive','restless','attrition'))
);
CREATE INDEX di_al_by_site_yr ON disciple_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class DiscipleAuditEntry:
    """Compact summary of a sect disciple morale audit."""
    morale_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_disciple_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_alc = _has_table(db, 'alchemy_order_logs')
    has_karma = _has_table(db, 'karma_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'disciple-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        eld = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not eld:
            continue
        pid = eld[0]
        alc_cancel = bool(
            has_alc
            and db.execute(
                "SELECT 1 FROM alchemy_order_logs WHERE settlement=? AND status='cancelled' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        karma_sev = bool(
            has_karma
            and db.execute(
                "SELECT 1 FROM karma_audit_logs WHERE settlement=? AND standing='severed' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (18 if alc_cancel else 0) + (20 if karma_sev else 0)
        morale = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if morale >= 68:
            status = 'cohesive'
        elif morale >= 42:
            status = 'restless'
        else:
            status = 'attrition'
        db.execute(
            '''INSERT INTO disciple_audit_logs(settlement,elder,year,morale_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, morale, status),
        )


def step(world, year):
    if not rules.get(world.db, 'disciple-audits-enabled'):
        return
    _step_disciple_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display sect disciple morale and retention audits."""
    for did, site_id, pid, yr, morale, status in page_rows(
        db,
        '''SELECT id,settlement,elder,year,morale_pct,status
           FROM disciple_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'DiscipleAudit #{did} | site #{site_id} elder #{pid} yr {yr} | '
            f'morale={morale}% ({status})'
        )
