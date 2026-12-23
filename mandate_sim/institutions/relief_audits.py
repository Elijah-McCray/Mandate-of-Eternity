"""Post-crisis public relief distribution audits and diversion tracking.

Implements Sections 026, 027, and 076 of the Mandate of Eternity specification:
- Logs `relief_audit_logs` checking `granary_transfer_logs` and
  `drought_ration_logs` accountability (`verified`, `shortfall`, `diverted`).
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE relief_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    auditor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    parcels_checked INTEGER NOT NULL CHECK(parcels_checked>=0),
    status TEXT NOT NULL CHECK(status IN ('verified','shortfall','diverted'))
);
CREATE INDEX rel_al_by_site_yr ON relief_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ReliefAuditEntry:
    """Compact summary of a public relief distribution audit."""
    parcels_checked: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_relief_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_xfer = _has_table(db, 'granary_transfer_logs')
    has_rat = _has_table(db, 'drought_ration_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'relief-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        aud = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not aud:
            continue
        pid = aud[0]
        blocked = bool(
            has_xfer
            and db.execute(
                "SELECT 1 FROM granary_transfer_logs WHERE settlement=? AND outcome='blocked' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        exhausted = bool(
            has_rat
            and db.execute(
                "SELECT 1 FROM drought_ration_logs WHERE settlement=? AND status='exhausted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        parcels = 8 + rng.randrange(24)
        roll = rng.randrange(100)
        if blocked or exhausted:
            status = 'shortfall' if roll < 70 else 'diverted'
        elif roll >= 20:
            status = 'verified'
        else:
            status = 'diverted'
        db.execute(
            '''INSERT INTO relief_audit_logs(settlement,auditor,year,parcels_checked,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, parcels, status),
        )


def step(world, year):
    if not rules.get(world.db, 'relief-audits-enabled'):
        return
    _step_relief_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display post-crisis public relief distribution audits."""
    for rid, site_id, pid, yr, parcels, status in page_rows(
        db,
        '''SELECT id,settlement,auditor,year,parcels_checked,status
           FROM relief_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ReliefAudit #{rid} | site #{site_id} auditor #{pid} yr {yr} | '
            f'parcels={parcels} ({status})'
        )
