"""Merchant warehouse custody inspections, shrinkage audits, and seal checks.

Implements Sections 027, 058, and 080 of the Mandate of Eternity specification:
- Logs `warehouse_audit_logs` recording integer inventory shrinkage units and
  custody status (`intact`, `shrinkage`, `breached`).
- Responds to same-year `watch_alarms` escalations and `climate_year_states`
  monsoons.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE warehouse_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    auditor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    shrinkage_units INTEGER NOT NULL CHECK(shrinkage_units>=0),
    status TEXT NOT NULL CHECK(status IN ('intact','shrinkage','breached'))
);
CREATE INDEX wal_by_site_yr ON warehouse_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class WarehouseAuditEntry:
    """Compact summary of a merchant warehouse custody audit."""
    shrinkage_units: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_warehouse_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_alarms = _has_table(db, 'watch_alarms')
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'wh-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        aud = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not aud:
            continue
        pid = aud[0]
        escalated = bool(
            has_alarms
            and db.execute(
                "SELECT 1 FROM watch_alarms WHERE settlement=? AND year=? AND outcome='escalated' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        monsoon = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='monsoon'",
                (site_id, year),
            ).fetchone()
        )
        roll = rng.randrange(100)
        if escalated and roll < 42:
            status = 'breached'
            shrink = 8 + rng.randrange(16)
        elif monsoon or roll < 26:
            status = 'shrinkage'
            shrink = 2 + rng.randrange(8)
        else:
            status = 'intact'
            shrink = 0
        db.execute(
            '''INSERT INTO warehouse_audit_logs(settlement,auditor,year,shrinkage_units,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, shrink, status),
        )


def step(world, year):
    if not rules.get(world.db, 'warehouse-audits-enabled'):
        return
    _step_warehouse_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display merchant warehouse custody inspections and shrinkage."""
    for wid, site_id, pid, yr, shrink, status in page_rows(
        db,
        '''SELECT id,settlement,auditor,year,shrinkage_units,status
           FROM warehouse_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'WarehouseAudit #{wid} | site #{site_id} auditor #{pid} yr {yr} | '
            f'shrink={shrink} ({status})'
        )
