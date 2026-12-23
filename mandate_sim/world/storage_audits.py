"""Spatial storage and containment vault seal audits tracking leakage risk.

Implements Sections 020 and 080 of the Mandate of Eternity specification:
- Logs `storage_audit_logs` recording integer seal integrity (`0..100`) and
  vault status (`sealed`, `worn`, `leaking`).
- Responds directly to `warehouse_audit_logs` breaches and
  `climate_audit_logs` extreme volatility.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE storage_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    custodian INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    seal_pct INTEGER NOT NULL CHECK(seal_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('sealed','worn','leaking'))
);
CREATE INDEX st_al_by_site_yr ON storage_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class StorageAuditEntry:
    """Compact summary of a spatial storage seal audit."""
    seal_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_storage_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_wh = _has_table(db, 'warehouse_audit_logs')
    has_clim = _has_table(db, 'climate_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'storage-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        cust = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not cust:
            continue
        pid = cust[0]
        breach = bool(
            has_wh
            and db.execute(
                "SELECT 1 FROM warehouse_audit_logs WHERE settlement=? AND status='breached' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        extreme = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_audit_logs WHERE settlement=? AND year=? AND volatility='extreme' LIMIT 1",
                (site_id, year),
            ).fetchone()
        )
        penalty = (22 if breach else 0) + (18 if extreme else 0)
        seal = max(5, min(100, 92 - rng.randrange(22) - penalty))
        if seal >= 68:
            status = 'sealed'
        elif seal >= 42:
            status = 'worn'
        else:
            status = 'leaking'
        db.execute(
            '''INSERT INTO storage_audit_logs(settlement,custodian,year,seal_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, seal, status),
        )


def step(world, year):
    if not rules.get(world.db, 'storage-audits-enabled'):
        return
    _step_storage_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display spatial storage and containment vault seal audits."""
    for sid, site_id, pid, yr, seal, status in page_rows(
        db,
        '''SELECT id,settlement,custodian,year,seal_pct,status
           FROM storage_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'StorageAudit #{sid} | site #{site_id} cust #{pid} yr {yr} | '
            f'seal={seal}% ({status})'
        )
