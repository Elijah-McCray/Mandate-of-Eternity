"""Settlement market price-stability, weight-scale, and supply stress audits.

Implements Sections 027, 058, and 077 of the Mandate of Eternity specification:
- Logs `market_audit_logs` recording integer stability index (`0..100`) and
  market condition (`orderly`, `volatile`, `distressed`).
- Responds directly to `caravan_audit_logs` raids and `mint_audit_logs`
  debasement or suspension.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE market_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    inspector INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    stability_pct INTEGER NOT NULL CHECK(stability_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('orderly','volatile','distressed'))
);
CREATE INDEX mk_al_by_site_yr ON market_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class MarketAuditEntry:
    """Compact summary of a settlement market stability audit."""
    stability_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_market_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_car = _has_table(db, 'caravan_audit_logs')
    has_mint = _has_table(db, 'mint_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'market-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        insp = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('merchant')) ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not insp:
            continue
        pid = insp[0]
        raided = bool(
            has_car
            and db.execute(
                "SELECT 1 FROM caravan_audit_logs WHERE settlement=? AND status='raided' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        debased = bool(
            has_mint
            and db.execute(
                "SELECT 1 FROM mint_audit_logs WHERE settlement=? AND status IN ('debased','suspended') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if raided else 0) + (20 if debased else 0)
        stab = max(5, min(100, 92 - rng.randrange(22) - penalty))
        if stab >= 68:
            status = 'orderly'
        elif stab >= 42:
            status = 'volatile'
        else:
            status = 'distressed'
        db.execute(
            '''INSERT INTO market_audit_logs(settlement,inspector,year,stability_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, stab, status),
        )


def step(world, year):
    if not rules.get(world.db, 'market-audits-enabled'):
        return
    _step_market_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display settlement market stability and supply audits."""
    for mid, site_id, pid, yr, stab, status in page_rows(
        db,
        '''SELECT id,settlement,inspector,year,stability_pct,status
           FROM market_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'MarketAudit #{mid} | site #{site_id} insp #{pid} yr {yr} | '
            f'stability={stab}% ({status})'
        )
