"""Sect talisman stockpile integrity and paper-grade compliance audits.

Implements Sections 022, 056, and 096 of the Mandate of Eternity specification:
- Logs `talisman_audit_logs` recording integer reliability percentage (`0..100`)
  and stock standing (`certified`, `degraded`, `condemned`).
- Responds directly to `talisman_qa_tests` stability readings and
  `paper_batches` stock quality grades.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE talisman_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    inscriber INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    reliability_pct INTEGER NOT NULL CHECK(reliability_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('certified','degraded','condemned'))
);
CREATE INDEX tl_al_by_site_yr ON talisman_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TalismanAuditEntry:
    """Compact summary of a sect talisman stockpile audit."""
    reliability_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_talisman_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_qa = _has_table(db, 'talisman_qa_tests')
    has_paper = _has_table(db, 'paper_batches')
    for (site_id,) in sites:
        rng = rng_for(seed, 'tal-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        insc = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe','artisan')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not insc:
            continue
        pid = insc[0]
        qa_low = bool(
            has_qa
            and db.execute(
                'SELECT 1 FROM talisman_qa_tests WHERE settlement=? AND stability_pct<50 AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        fine_paper = bool(
            has_paper
            and db.execute(
                "SELECT 1 FROM paper_batches WHERE settlement=? AND grade='imperial_rag' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        rel = max(5, min(100, 84 + (8 if fine_paper else 0) - (26 if qa_low else 0) - rng.randrange(20)))
        if rel >= 68:
            status = 'certified'
        elif rel >= 42:
            status = 'degraded'
        else:
            status = 'condemned'
        db.execute(
            '''INSERT INTO talisman_audit_logs
               (settlement,inscriber,year,reliability_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, rel, status),
        )


def step(world, year):
    if not rules.get(world.db, 'talisman-audits-enabled'):
        return
    _step_talisman_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, rel, status in page_rows(
        db,
        '''SELECT id,settlement,inscriber,year,reliability_pct,status
           FROM talisman_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'TalismanAudit #{aid} site #{site} inscriber #{pid} yr {yr} '
            f'[{status}] | reliability {rel}%'
        )
