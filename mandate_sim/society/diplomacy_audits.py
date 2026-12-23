"""Diplomatic envoy standing and treaty-corridor tension audits.

Implements Sections 026, 060, and 076 of the Mandate of Eternity specification:
- Logs `diplomacy_audit_logs` recording integer goodwill percentage (`0..100`)
  and diplomatic standing (`cordial`, `cool`, `hostile`).
- Responds directly to `treaty_audit_logs` violations and
  `boundary_inspections` disputed markers.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE diplomacy_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    envoy INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    goodwill_pct INTEGER NOT NULL CHECK(goodwill_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('cordial','cool','hostile'))
);
CREATE INDEX dp_al_by_site_yr ON diplomacy_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class DiplomacyAuditEntry:
    """Compact summary of a settlement diplomatic standing audit."""
    goodwill_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_diplomacy_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_treaty = _has_table(db, 'treaty_audit_logs')
    has_bound = _has_table(db, 'boundary_inspections')
    for (site_id,) in sites:
        rng = rng_for(seed, 'dip-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        envoy = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not envoy:
            continue
        pid = envoy[0]
        viol = bool(
            has_treaty
            and db.execute(
                "SELECT 1 FROM treaty_audit_logs WHERE settlement=? AND verdict='violated' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        disp = bool(
            has_bound
            and db.execute(
                "SELECT 1 FROM boundary_inspections WHERE settlement=? AND status='disputed' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (24 if viol else 0) + (18 if disp else 0)
        goodwill = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if goodwill >= 68:
            status = 'cordial'
        elif goodwill >= 42:
            status = 'cool'
        else:
            status = 'hostile'
        db.execute(
            '''INSERT INTO diplomacy_audit_logs
               (settlement,envoy,year,goodwill_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, goodwill, status),
        )


def step(world, year):
    if not rules.get(world.db, 'diplomacy-audits-enabled'):
        return
    _step_diplomacy_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, gw, status in page_rows(
        db,
        '''SELECT id,settlement,envoy,year,goodwill_pct,status
           FROM diplomacy_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'DiplomacyAudit #{aid} site #{site} envoy #{pid} yr {yr} '
            f'[{status}] | goodwill {gw}%'
        )
