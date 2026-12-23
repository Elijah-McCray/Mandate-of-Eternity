"""Guild auction fairness, reserve compliance, and settlement audits.

Implements Sections 027, 058, and 077 of the Mandate of Eternity specification:
- Logs `auction_audit_logs` recording integer integrity percentage (`0..100`)
  and auction standing (`fair`, `irregular`, `rigged`).
- Responds directly to `market_audit_logs` volatility/disorder and
  `guild_auction_lots` volume.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE auction_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    auditor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    integrity_pct INTEGER NOT NULL CHECK(integrity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('fair','irregular','rigged'))
);
CREATE INDEX au_al_by_site_yr ON auction_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class AuctionAuditEntry:
    """Compact summary of a guild auction fairness audit."""
    integrity_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_auction_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_mkt = _has_table(db, 'market_audit_logs')
    has_lots = _has_table(db, 'guild_auction_lots')
    for (site_id,) in sites:
        rng = rng_for(seed, 'auct-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        aud = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not aud:
            continue
        pid = aud[0]
        mkt_bad = bool(
            has_mkt
            and db.execute(
                "SELECT 1 FROM market_audit_logs WHERE settlement=? AND status<>'orderly' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        lot_cnt = 0
        if has_lots:
            lot_cnt = db.execute(
                'SELECT count(*) FROM guild_auction_lots WHERE settlement=? AND year=?',
                (site_id, year),
            ).fetchone()[0]
        penalty = (22 if mkt_bad else 0) + min(18, lot_cnt * 4)
        integ = max(5, min(100, 90 - rng.randrange(22) - penalty))
        if integ >= 68:
            status = 'fair'
        elif integ >= 42:
            status = 'irregular'
        else:
            status = 'rigged'
        db.execute(
            '''INSERT INTO auction_audit_logs
               (settlement,auditor,year,integrity_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, integ, status),
        )


def step(world, year):
    if not rules.get(world.db, 'auction-audits-enabled'):
        return
    _step_auction_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, integ, status in page_rows(
        db,
        '''SELECT id,settlement,auditor,year,integrity_pct,status
           FROM auction_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'AuctionAudit #{aid} site #{site} auditor #{pid} yr {yr} '
            f'[{status}] | integrity {integ}%'
        )
