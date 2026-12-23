"""Currency mint assay audits, coin purity scoring, and debasement flags.

Implements Sections 027, 058, and 077 of the Mandate of Eternity specification:
- Logs `mint_audit_logs` recording integer coin purity percentage (`0..100`)
  and assay verdict (`sound`, `debased`, `suspended`).
- Responds to `tax_remittance_logs` delinquencies and `guild_audit_logs`
  insolvency pressure.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE mint_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    assayer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    purity_pct INTEGER NOT NULL CHECK(purity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('sound','debased','suspended'))
);
CREATE INDEX mi_al_by_site_yr ON mint_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class MintAuditEntry:
    """Compact summary of a currency mint assay audit."""
    purity_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_mint_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_tax = _has_table(db, 'tax_remittance_logs')
    has_guild = _has_table(db, 'guild_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'mint-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        ass = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan','merchant')) ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not ass:
            continue
        pid = ass[0]
        delinq = bool(
            has_tax
            and db.execute(
                "SELECT 1 FROM tax_remittance_logs WHERE settlement=? AND status='delinquent' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        insolv = bool(
            has_guild
            and db.execute(
                "SELECT 1 FROM guild_audit_logs WHERE settlement=? AND status='insolvent' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (18 if delinq else 0) + (22 if insolv else 0)
        purity = max(15, min(100, 96 - rng.randrange(16) - penalty))
        if purity >= 82:
            status = 'sound'
        elif purity >= 58:
            status = 'debased'
        else:
            status = 'suspended'
        db.execute(
            '''INSERT INTO mint_audit_logs(settlement,assayer,year,purity_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, purity, status),
        )


def step(world, year):
    if not rules.get(world.db, 'mint-audits-enabled'):
        return
    _step_mint_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display currency mint assay audits and purity ratings."""
    for mid, site_id, pid, yr, pur, status in page_rows(
        db,
        '''SELECT id,settlement,assayer,year,purity_pct,status
           FROM mint_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'MintAudit #{mid} | site #{site_id} assayer #{pid} yr {yr} | '
            f'purity={pur}% ({status})'
        )
