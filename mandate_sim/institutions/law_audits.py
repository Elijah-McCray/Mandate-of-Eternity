"""Law-enforcement backlog and judicial fairness audits.

Implements Sections 028, 059, and 075 of the Mandate of Eternity specification:
- Logs `law_audit_logs` recording integer compliance percentage (`0..100`) and
  judicial standing (`orderly`, `backlogged`, `failing`).
- Responds directly to `prison_audit_logs` crowded/breached facilities and
  `institutional_tribunal_rulings` unresolved dispute volume.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE law_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    magistrate INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    compliance_pct INTEGER NOT NULL CHECK(compliance_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('orderly','backlogged','failing'))
);
CREATE INDEX lw_al_by_site_yr ON law_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class LawAuditEntry:
    """Compact summary of a settlement law-enforcement audit."""
    compliance_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_law_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_prison = _has_table(db, 'prison_audit_logs')
    has_trib = _has_table(db, 'institutional_tribunal_rulings')
    for (site_id,) in sites:
        rng = rng_for(seed, 'law-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        mag = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not mag:
            continue
        pid = mag[0]
        p_bad = bool(
            has_prison
            and db.execute(
                "SELECT 1 FROM prison_audit_logs WHERE settlement=? AND status IN ('crowded','breached') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        t_cnt = 0
        if has_trib:
            t_cnt = db.execute(
                'SELECT count(*) FROM institutional_tribunal_rulings WHERE settlement=? AND year=?',
                (site_id, year),
            ).fetchone()[0]
        penalty = (22 if p_bad else 0) + min(18, t_cnt * 4)
        comp = max(5, min(100, 90 - rng.randrange(22) - penalty))
        if comp >= 68:
            status = 'orderly'
        elif comp >= 42:
            status = 'backlogged'
        else:
            status = 'failing'
        db.execute(
            '''INSERT INTO law_audit_logs
               (settlement,magistrate,year,compliance_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, comp, status),
        )


def step(world, year):
    if not rules.get(world.db, 'law-audits-enabled'):
        return
    _step_law_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, comp, status in page_rows(
        db,
        '''SELECT id,settlement,magistrate,year,compliance_pct,status
           FROM law_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'LawAudit #{aid} site #{site} magistrate #{pid} yr {yr} '
            f'[{status}] | compliance {comp}%'
        )
