"""Institutional succession readiness and leadership continuity audits.

Implements Sections 025, 059, and 075 of the Mandate of Eternity specification:
- Logs `succession_audit_logs` recording integer continuity percentage (`0..100`)
  and succession standing (`assured`, `uncertain`, `contested`).
- Responds directly to `charter_review_logs` violations and
  `disciple_audit_logs` attrition.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE succession_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    chronicler INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    continuity_pct INTEGER NOT NULL CHECK(continuity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('assured','uncertain','contested'))
);
CREATE INDEX succession_audit_logs_by_site_yr ON succession_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SuccessionAuditEntry:
    """Compact summary of an institutional succession continuity audit."""
    continuity_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_succession_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_ch = _has_table(db, 'charter_review_logs')
    has_disc = _has_table(db, 'disciple_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'succ-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        chron = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not chron:
            continue
        pid = chron[0]
        viol = bool(
            has_ch
            and db.execute(
                "SELECT 1 FROM charter_review_logs WHERE settlement=? AND verdict='violated' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        attr = bool(
            has_disc
            and db.execute(
                "SELECT 1 FROM disciple_audit_logs WHERE settlement=? AND status='attrition' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (24 if viol else 0) + (20 if attr else 0)
        cont = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if cont >= 68:
            status = 'assured'
        elif cont >= 42:
            status = 'uncertain'
        else:
            status = 'contested'
        db.execute(
            '''INSERT INTO succession_audit_logs
               (settlement,chronicler,year,continuity_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, cont, status),
        )


def step(world, year):
    if not rules.get(world.db, 'succession-audits-enabled'):
        return
    _step_succession_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, cont, status in page_rows(
        db,
        '''SELECT id,settlement,chronicler,year,continuity_pct,status
           FROM succession_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SuccessionAudit #{aid} site #{site} chronicler #{pid} yr {yr} '
            f'[{status}] | continuity {cont}%'
        )
