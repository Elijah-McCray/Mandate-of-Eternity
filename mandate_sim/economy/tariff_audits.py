"""Trade tariff compliance and smuggling leakage audits.

Implements Sections 026, 027, and 076 of the Mandate of Eternity specification:
- Logs `tariff_audit_logs` recording integer collection percentage (`0..100`)
  and customs standing (`compliant`, `leaky`, `evaded`).
- Responds directly to `toll_audit_logs` shortfalls and `freight_audit_logs`
  corridor congestion or stalls.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tariff_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    collector INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    collection_pct INTEGER NOT NULL CHECK(collection_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('compliant','leaky','evaded'))
);
CREATE INDEX tf_al_by_site_yr ON tariff_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TariffAuditEntry:
    """Compact summary of a trade tariff compliance audit."""
    collection_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_tariff_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_toll = _has_table(db, 'toll_audit_logs')
    has_fr = _has_table(db, 'freight_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'tariff-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        col = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not col:
            continue
        pid = col[0]
        toll_short = bool(
            has_toll
            and db.execute(
                'SELECT 1 FROM toll_audit_logs WHERE settlement=? AND collected_toll < expected_toll AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        fr_bad = bool(
            has_fr
            and db.execute(
                "SELECT 1 FROM freight_audit_logs WHERE settlement=? AND status IN ('congested','stalled') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if toll_short else 0) + (20 if fr_bad else 0)
        pct = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if pct >= 68:
            status = 'compliant'
        elif pct >= 42:
            status = 'leaky'
        else:
            status = 'evaded'
        db.execute(
            '''INSERT INTO tariff_audit_logs
               (settlement,collector,year,collection_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, pct, status),
        )


def step(world, year):
    if not rules.get(world.db, 'tariff-audits-enabled'):
        return
    _step_tariff_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, pct, status in page_rows(
        db,
        '''SELECT id,settlement,collector,year,collection_pct,status
           FROM tariff_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'TariffAudit #{aid} site #{site} collector #{pid} yr {yr} '
            f'[{status}] | collection {pct}%'
        )
