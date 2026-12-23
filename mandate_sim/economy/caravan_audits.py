"""Post-journey caravan cargo audits, loss verification, and raid reporting.

Implements Sections 026, 027, and 052 of the Mandate of Eternity specification:
- Logs `caravan_audit_logs` tracking cargo intact percentage (`0..100`) and
  arrival status (`complete`, `damaged`, `raided`).
- Links cargo losses directly to `caravan_escorts` skirmishes and
  `courier_station_logs` halted relay stations.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE caravan_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    factor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    intact_pct INTEGER NOT NULL CHECK(intact_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('complete','damaged','raided'))
);
CREATE INDEX car_al_by_site_yr ON caravan_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class CaravanAuditEntry:
    """Compact summary of a post-journey caravan cargo audit."""
    intact_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_caravan_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_esc = _has_table(db, 'caravan_escorts')
    has_sta = _has_table(db, 'courier_station_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'caravan-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        fac = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not fac:
            continue
        pid = fac[0]
        skirmish = bool(
            has_esc
            and db.execute(
                "SELECT 1 FROM caravan_escorts WHERE origin_site=? AND outcome='skirmish' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        halted = bool(
            has_sta
            and db.execute(
                "SELECT 1 FROM courier_station_logs WHERE settlement=? AND readiness='halted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (26 if skirmish else 0) + (16 if halted else 0)
        intact = max(10, min(100, 96 - rng.randrange(18) - penalty))
        if intact >= 80:
            status = 'complete'
        elif intact >= 55:
            status = 'damaged'
        else:
            status = 'raided'
        db.execute(
            '''INSERT INTO caravan_audit_logs(settlement,factor,year,intact_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, intact, status),
        )


def step(world, year):
    if not rules.get(world.db, 'caravan-audits-enabled'):
        return
    _step_caravan_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display post-journey caravan cargo audits."""
    for cid, site_id, pid, yr, intact, status in page_rows(
        db,
        '''SELECT id,settlement,factor,year,intact_pct,status
           FROM caravan_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'CaravanAudit #{cid} | site #{site_id} factor #{pid} yr {yr} | '
            f'intact={intact}% ({status})'
        )
