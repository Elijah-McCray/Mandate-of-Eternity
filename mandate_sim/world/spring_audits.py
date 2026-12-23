"""Spirit-spring ambient qi flow audits, purity tracking, and depletion alerts.

Implements Sections 011, 023, and 090 of the Mandate of Eternity specification:
- Logs `spring_audit_logs` recording integer flow index (`0..100`), purity
  score (`0..100`), and spring status (`abundant`, `steady`, `diminished`).
- Degrades flow/purity when local `ecological_pollution_sites` are critical
  or `climate_year_states` shows drought.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE spring_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    surveyor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    flow_index INTEGER NOT NULL CHECK(flow_index BETWEEN 0 AND 100),
    purity_pct INTEGER NOT NULL CHECK(purity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('abundant','steady','diminished'))
);
CREATE INDEX sal_by_site_yr ON spring_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SpringAuditEntry:
    """Compact summary of a spirit-spring flow and purity audit."""
    flow_index: int
    purity_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_springs(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_poll = _has_table(db, 'ecological_pollution_sites')
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'spring-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        surv = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not surv:
            continue
        pid = surv[0]
        polluted = bool(
            has_poll
            and db.execute(
                "SELECT 1 FROM ecological_pollution_sites WHERE settlement=? AND status='critical' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        drought = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='drought'",
                (site_id, year),
            ).fetchone()
        )
        flow = max(5, min(100, 58 + rng.randrange(36) - (24 if drought else 0)))
        purity = max(5, min(100, 68 + rng.randrange(28) - (32 if polluted else 0)))
        if flow >= 72 and purity >= 72:
            status = 'abundant'
        elif flow >= 42 and purity >= 42:
            status = 'steady'
        else:
            status = 'diminished'
        db.execute(
            '''INSERT INTO spring_audit_logs(settlement,surveyor,year,flow_index,purity_pct,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, flow, purity, status),
        )


def step(world, year):
    if not rules.get(world.db, 'spring-audits-enabled'):
        return
    _step_springs(world.db, year, world.seed)


def inspect(db, page=1):
    """Display spirit-spring flow audits and purity tracking."""
    for sid, site_id, pid, yr, flow, purity, status in page_rows(
        db,
        '''SELECT id,settlement,surveyor,year,flow_index,purity_pct,status
           FROM spring_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SpringAudit #{sid} | site #{site_id} surveyor #{pid} yr {yr} | '
            f'flow={flow} purity={purity}% ({status})'
        )
