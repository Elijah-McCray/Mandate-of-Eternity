"""Quarry face stability inspections, runoff checks, and collapse alerts.

Implements Sections 020, 023, and 090 of the Mandate of Eternity specification:
- Logs `quarry_audit_logs` recording wall stability index (`0..100`) and safety
  status (`sound`, `warning`, `collapsed`).
- Increases collapse risk during `climate_year_states` monsoons or when
  `ore_deposits` show exhausted faces.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE quarry_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    inspector INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    stability_pct INTEGER NOT NULL CHECK(stability_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('sound','warning','collapsed'))
);
CREATE INDEX qal_by_site_yr ON quarry_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class QuarryAuditEntry:
    """Compact summary of a quarry stability safety inspection."""
    stability_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_quarry_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_ore = _has_table(db, 'ore_deposits')
    for (site_id,) in sites:
        rng = rng_for(seed, 'quarry-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        insp = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('miner')) ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not insp:
            continue
        pid = insp[0]
        monsoon = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='monsoon'",
                (site_id, year),
            ).fetchone()
        )
        exhausted = bool(
            has_ore
            and db.execute(
                "SELECT 1 FROM ore_deposits WHERE settlement=? AND status='exhausted' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        penalty = (22 if monsoon else 0) + (18 if exhausted else 0)
        stability = max(5, min(100, 88 - rng.randrange(28) - penalty))
        if stability >= 68:
            status = 'sound'
        elif stability >= 40:
            status = 'warning'
        else:
            status = 'collapsed'
        db.execute(
            '''INSERT INTO quarry_audit_logs(settlement,inspector,year,stability_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, stability, status),
        )


def step(world, year):
    if not rules.get(world.db, 'quarry-audits-enabled'):
        return
    _step_quarry_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display quarry face stability inspections and safety status."""
    for qid, site_id, pid, yr, stab, status in page_rows(
        db,
        '''SELECT id,settlement,inspector,year,stability_pct,status
           FROM quarry_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'QuarryAudit #{qid} | site #{site_id} insp #{pid} yr {yr} | '
            f'stability={stab}% ({status})'
        )
