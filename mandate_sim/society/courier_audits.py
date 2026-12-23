"""Courier relay timeliness and post-network continuity audits.

Implements Sections 027, 052, and 089 of the Mandate of Eternity specification:
- Logs `courier_audit_logs` recording integer reliability percentage (`0..100`)
  and relay standing (`prompt`, `delayed`, `severed`).
- Responds directly to `courier_station_logs` halted stations and
  `beacon_transmissions` failed visibility relays.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE courier_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    postmaster INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    reliability_pct INTEGER NOT NULL CHECK(reliability_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('prompt','delayed','severed'))
);
CREATE INDEX cr_rd_by_site_yr ON courier_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class CourierAuditEntry:
    """Compact summary of a courier relay timeliness audit."""
    reliability_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_courier_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_cs = _has_table(db, 'courier_station_logs')
    has_bc = _has_table(db, 'beacon_transmissions')
    for (site_id,) in sites:
        rng = rng_for(seed, 'cour-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        pm = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not pm:
            continue
        pid = pm[0]
        halted = bool(
            has_cs
            and db.execute(
                "SELECT 1 FROM courier_station_logs WHERE settlement=? AND readiness='halted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        failed = bool(
            has_bc
            and db.execute(
                "SELECT 1 FROM beacon_transmissions WHERE settlement=? AND visibility='failed' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if halted else 0) + (20 if failed else 0)
        rel = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if rel >= 68:
            status = 'prompt'
        elif rel >= 42:
            status = 'delayed'
        else:
            status = 'severed'
        db.execute(
            '''INSERT INTO courier_audit_logs
               (settlement,postmaster,year,reliability_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, rel, status),
        )


def step(world, year):
    if not rules.get(world.db, 'courier-audits-enabled'):
        return
    _step_courier_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, rel, status in page_rows(
        db,
        '''SELECT id,settlement,postmaster,year,reliability_pct,status
           FROM courier_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'CourierAudit #{aid} site #{site} postmaster #{pid} yr {yr} '
            f'[{status}] | reliability {rel}%'
        )
