"""Local school stipend and academy endowment sufficiency audits.

Implements Sections 025, 053, and 075 of the Mandate of Eternity specification:
- Logs `school_funding_audits` recording integer funding percentage (`0..100`)
  and endowment standing (`endowed`, `tight`, `underfunded`).
- Responds directly to `school_audit_logs` underfunded status and
  `academy_audit_logs` probation or suspension.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE school_funding_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    bursar INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    funding_pct INTEGER NOT NULL CHECK(funding_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('endowed','tight','underfunded'))
);
CREATE INDEX sf_al_by_site_yr ON school_funding_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SchoolFundingAuditEntry:
    """Compact summary of a school and academy funding audit."""
    funding_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_school_funding(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_sch = _has_table(db, 'school_audit_logs')
    has_ac = _has_table(db, 'academy_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'sf-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        bur = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not bur:
            continue
        pid = bur[0]
        sch_bad = bool(
            has_sch
            and db.execute(
                "SELECT 1 FROM school_audit_logs WHERE settlement=? AND status='underfunded' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        ac_bad = bool(
            has_ac
            and db.execute(
                "SELECT 1 FROM academy_audit_logs WHERE settlement=? AND status IN ('probation','suspended') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if sch_bad else 0) + (20 if ac_bad else 0)
        fund = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if fund >= 68:
            status = 'endowed'
        elif fund >= 42:
            status = 'tight'
        else:
            status = 'underfunded'
        db.execute(
            '''INSERT INTO school_funding_audits
               (settlement,bursar,year,funding_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, fund, status),
        )


def step(world, year):
    if not rules.get(world.db, 'school-funding-audits-enabled'):
        return
    _step_school_funding(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, fund, status in page_rows(
        db,
        '''SELECT id,settlement,bursar,year,funding_pct,status
           FROM school_funding_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SchoolFunding #{aid} site #{site} bursar #{pid} yr {yr} '
            f'[{status}] | funding {fund}%'
        )
