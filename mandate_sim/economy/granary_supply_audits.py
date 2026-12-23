"""Regional granary reserve adequacy and relief-pipeline audits.

Implements Sections 027, 073, and 077 of the Mandate of Eternity specification:
- Logs `granary_supply_logs` recording integer reserve sufficiency (`0..100`)
  and reserve standing (`surplus`, `tight`, `critical`).
- Responds directly to `granary_audit_logs` shortfalls and
  `granary_transfer_logs` blocked relief shipments.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE granary_supply_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    quartermaster INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    reserve_pct INTEGER NOT NULL CHECK(reserve_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('surplus','tight','critical'))
);
CREATE INDEX gs_al_by_site_yr ON granary_supply_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class GranarySupplyEntry:
    """Compact summary of a granary reserve adequacy audit."""
    reserve_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_granary_supply(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_ga = _has_table(db, 'granary_audit_logs')
    has_gt = _has_table(db, 'granary_transfer_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'gran-sup', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        qm = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not qm:
            continue
        pid = qm[0]
        short = bool(
            has_ga
            and db.execute(
                "SELECT 1 FROM granary_audit_logs WHERE settlement=? AND status='shortfall' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        blocked = bool(
            has_gt
            and db.execute(
                "SELECT 1 FROM granary_transfer_logs WHERE settlement=? AND outcome='blocked' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (24 if short else 0) + (20 if blocked else 0)
        res = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if res >= 68:
            status = 'surplus'
        elif res >= 42:
            status = 'tight'
        else:
            status = 'critical'
        db.execute(
            '''INSERT INTO granary_supply_logs
               (settlement,quartermaster,year,reserve_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, res, status),
        )


def step(world, year):
    if not rules.get(world.db, 'granary-supply-audits-enabled'):
        return
    _step_granary_supply(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, res, status in page_rows(
        db,
        '''SELECT id,settlement,quartermaster,year,reserve_pct,status
           FROM granary_supply_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'GranarySupply #{aid} site #{site} qm #{pid} yr {yr} '
            f'[{status}] | reserve {res}%'
        )
