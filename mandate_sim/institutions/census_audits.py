"""Civic population census audits and roll discrepancy reconciliation logs.

Implements Sections 026, 059, and 076 of the Mandate of Eternity specification:
- Logs `census_audit_logs` comparing authoritative living `people` counts at
  a settlement against reported fiscal rolls.
- Tracks discrepancy count and audit status (`accurate`, `undercount`,
  `disputed`) driven by clerk comprehension.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE census_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    auditor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    actual_count INTEGER NOT NULL CHECK(actual_count>=0),
    reported_count INTEGER NOT NULL CHECK(reported_count>=0),
    status TEXT NOT NULL CHECK(status IN ('accurate','undercount','disputed'))
);
CREATE INDEX cal_by_site_yr ON census_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class CensusSummary:
    """Compact summary of a civic census reconciliation audit."""
    actual_count: int
    reported_count: int
    status: str


def _step_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    for (site_id,) in sites:
        rng = rng_for(seed, 'census-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        auditor = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not auditor:
            continue
        pid, comp = auditor
        actual = db.execute(
            'SELECT count(*) FROM people WHERE home=? AND death IS NULL',
            (site_id,),
        ).fetchone()[0]
        if comp >= 65 and rng.randrange(100) < 68:
            reported = actual
            status = 'accurate'
        elif rng.randrange(100) < 72:
            gap = min(actual, 1 + rng.randrange(max(2, actual // 10 + 1)))
            reported = max(0, actual - gap)
            status = 'undercount'
        else:
            reported = max(0, actual + rng.randrange(5) - 2)
            status = 'disputed'
        db.execute(
            '''INSERT INTO census_audit_logs(settlement,auditor,year,actual_count,reported_count,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, actual, reported, status),
        )


def step(world, year):
    if not rules.get(world.db, 'census-audits-enabled'):
        return
    _step_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display civic census audits and roll discrepancy statuses."""
    for cid, site_id, pid, yr, act, rep, status in page_rows(
        db,
        '''SELECT id,settlement,auditor,year,actual_count,reported_count,status
           FROM census_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Census #{cid} | site #{site_id} auditor #{pid} yr {yr} | '
            f'actual={act} reported={rep} ({status})'
        )
