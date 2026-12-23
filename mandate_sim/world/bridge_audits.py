"""Structural crossing bridge inspections, load restrictions, and closure audits.

Implements Sections 026, 052, and 076 of the Mandate of Eternity specification:
- Logs `bridge_audit_logs` recording structural integrity (`0..100`) and access
  status (`sound`, `restricted`, `closed`).
- Responds directly to `river_gauge_readings` flood watches and
  `crossing_bridges` closed spans.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE bridge_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    engineer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    integrity_pct INTEGER NOT NULL CHECK(integrity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('sound','restricted','closed'))
);
CREATE INDEX br_al_by_site_yr ON bridge_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class BridgeAuditEntry:
    """Compact summary of a crossing bridge structural inspection."""
    integrity_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_bridge_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_gauge = _has_table(db, 'river_gauge_readings')
    has_bridge = _has_table(db, 'crossing_bridges')
    for (site_id,) in sites:
        rng = rng_for(seed, 'bridge-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        eng = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not eng:
            continue
        pid = eng[0]
        flood = bool(
            has_gauge
            and db.execute(
                "SELECT 1 FROM river_gauge_readings WHERE settlement=? AND year=? AND alert_status='flood_watch' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        closed = bool(
            has_bridge
            and db.execute(
                "SELECT 1 FROM crossing_bridges WHERE settlement=? AND status='closed' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        penalty = (22 if flood else 0) + (24 if closed else 0)
        integ = max(5, min(100, 92 - rng.randrange(24) - penalty))
        if integ >= 68:
            status = 'sound'
        elif integ >= 42:
            status = 'restricted'
        else:
            status = 'closed'
        db.execute(
            '''INSERT INTO bridge_audit_logs(settlement,engineer,year,integrity_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, integ, status),
        )


def step(world, year):
    if not rules.get(world.db, 'bridge-audits-enabled'):
        return
    _step_bridge_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display structural crossing bridge inspections."""
    for bid, site_id, pid, yr, integ, status in page_rows(
        db,
        '''SELECT id,settlement,engineer,year,integrity_pct,status
           FROM bridge_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'BridgeAudit #{bid} | site #{site_id} eng #{pid} yr {yr} | '
            f'integrity={integ}% ({status})'
        )
