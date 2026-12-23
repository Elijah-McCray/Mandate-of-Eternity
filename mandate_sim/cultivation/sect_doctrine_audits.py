"""Sect doctrine orthodoxy and canon alignment audits.

Implements Sections 025, 068, and 092 of the Mandate of Eternity specification:
- Logs `doctrine_audit_logs` recording integer orthodoxy percentage (`0..100`)
  and doctrinal standing (`orthodox`, `divergent`, `schismatic`).
- Responds directly to `scripture_exam_logs` retakes and
  `translation_editions` clean vs drifted status.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE doctrine_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    preceptor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    orthodoxy_pct INTEGER NOT NULL CHECK(orthodoxy_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('orthodox','divergent','schismatic'))
);
CREATE INDEX dc_al_by_site_yr ON doctrine_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class DoctrineAuditEntry:
    """Compact summary of a sect doctrine orthodoxy audit."""
    orthodoxy_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_doctrine_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_exam = _has_table(db, 'scripture_exam_logs')
    has_trans = _has_table(db, 'translation_editions')
    for (site_id,) in sites:
        rng = rng_for(seed, 'doc-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        prec = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not prec:
            continue
        pid = prec[0]
        retake = bool(
            has_exam
            and db.execute(
                "SELECT 1 FROM scripture_exam_logs WHERE settlement=? AND outcome='retake' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        drifted = bool(
            has_trans
            and db.execute(
                "SELECT 1 FROM translation_editions WHERE settlement=? AND drift_status<>'clean' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if retake else 0) + (20 if drifted else 0)
        orth = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if orth >= 68:
            status = 'orthodox'
        elif orth >= 42:
            status = 'divergent'
        else:
            status = 'schismatic'
        db.execute(
            '''INSERT INTO doctrine_audit_logs
               (settlement,preceptor,year,orthodoxy_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, orth, status),
        )


def step(world, year):
    if not rules.get(world.db, 'doctrine-audits-enabled'):
        return
    _step_doctrine_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, orth, status in page_rows(
        db,
        '''SELECT id,settlement,preceptor,year,orthodoxy_pct,status
           FROM doctrine_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'DoctrineAudit #{aid} site #{site} preceptor #{pid} yr {yr} '
            f'[{status}] | orthodoxy {orth}%'
        )
