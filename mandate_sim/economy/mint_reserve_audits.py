"""Mint bullion backing and local coinage reserve audits.

Implements Sections 027, 058, and 077 of the Mandate of Eternity specification:
- Logs `mint_reserve_audits` recording integer backing percentage (`0..100`)
  and treasury standing (`backed`, `thin`, `debased`).
- Responds directly to `mint_audit_logs` debased/suspended assays and
  `credit_audit_logs` defaulted exposures.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE mint_reserve_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    assayer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    backing_pct INTEGER NOT NULL CHECK(backing_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('backed','thin','debased'))
);
CREATE INDEX mr_al_by_site_yr ON mint_reserve_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class MintReserveAuditEntry:
    """Compact summary of a mint bullion backing audit."""
    backing_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_mint_reserves(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_ma = _has_table(db, 'mint_audit_logs')
    has_cr = _has_table(db, 'credit_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'mr-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        ass = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('merchant')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not ass:
            continue
        pid = ass[0]
        ma_bad = bool(
            has_ma
            and db.execute(
                "SELECT 1 FROM mint_audit_logs WHERE settlement=? AND status IN ('debased','suspended') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        cr_bad = bool(
            has_cr
            and db.execute(
                "SELECT 1 FROM credit_audit_logs WHERE settlement=? AND status='defaulted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (24 if ma_bad else 0) + (20 if cr_bad else 0)
        back = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if back >= 68:
            status = 'backed'
        elif back >= 42:
            status = 'thin'
        else:
            status = 'debased'
        db.execute(
            '''INSERT INTO mint_reserve_audits
               (settlement,assayer,year,backing_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, back, status),
        )


def step(world, year):
    if not rules.get(world.db, 'mint-reserve-audits-enabled'):
        return
    _step_mint_reserves(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, back, status in page_rows(
        db,
        '''SELECT id,settlement,assayer,year,backing_pct,status
           FROM mint_reserve_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'MintReserve #{aid} site #{site} assayer #{pid} yr {yr} '
            f'[{status}] | backing {back}%'
        )
