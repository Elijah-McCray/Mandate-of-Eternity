"""Salt monopoly reserve integrity and warehouse storage audits.

Implements Sections 027, 058, and 077 of the Mandate of Eternity specification:
- Logs `salt_reserve_audits` recording integer integrity percentage (`0..100`)
  and depot standing (`stocked`, `short`, `compromised`).
- Responds directly to `warehouse_audit_logs` breached/shrinkage status and
  `salt_batches` duty receipts.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE salt_reserve_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    factor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    integrity_pct INTEGER NOT NULL CHECK(integrity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('stocked','short','compromised'))
);
CREATE INDEX sr_al_by_site_yr ON salt_reserve_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SaltReserveAuditEntry:
    """Compact summary of a salt monopoly reserve audit."""
    integrity_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_salt_reserves(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_wh = _has_table(db, 'warehouse_audit_logs')
    has_sb = _has_table(db, 'salt_batches')
    for (site_id,) in sites:
        rng = rng_for(seed, 'sr-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        fac = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not fac:
            continue
        pid = fac[0]
        wh_bad = bool(
            has_wh
            and db.execute(
                "SELECT 1 FROM warehouse_audit_logs WHERE settlement=? AND status IN ('shrinkage','breached') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        sb_ok = bool(
            has_sb
            and db.execute(
                'SELECT 1 FROM salt_batches WHERE settlement=? AND duty_paid>0 AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        integ = max(5, min(100, 82 + (8 if sb_ok else 0) - (26 if wh_bad else 0) - rng.randrange(20)))
        if integ >= 68:
            status = 'stocked'
        elif integ >= 42:
            status = 'short'
        else:
            status = 'compromised'
        db.execute(
            '''INSERT INTO salt_reserve_audits
               (settlement,factor,year,integrity_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, integ, status),
        )


def step(world, year):
    if not rules.get(world.db, 'salt-reserve-audits-enabled'):
        return
    _step_salt_reserves(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, integ, status in page_rows(
        db,
        '''SELECT id,settlement,factor,year,integrity_pct,status
           FROM salt_reserve_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SaltReserve #{aid} site #{site} factor #{pid} yr {yr} '
            f'[{status}] | integrity {integ}%'
        )
