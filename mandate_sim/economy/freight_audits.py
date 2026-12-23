"""Freight corridor capacity and manifest completion audits.

Implements Sections 027, 052, and 106 of the Mandate of Eternity specification:
- Logs `freight_audit_logs` recording integer throughput percentage (`0..100`)
  and corridor standing (`clear`, `congested`, `stalled`).
- Responds directly to `caravan_audit_logs` raids/damage and
  `dock_audit_logs` restricted or closed docks.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE freight_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    factor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    throughput_pct INTEGER NOT NULL CHECK(throughput_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('clear','congested','stalled'))
);
CREATE INDEX fr_al_by_site_yr ON freight_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class FreightAuditEntry:
    """Compact summary of a freight corridor throughput audit."""
    throughput_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_freight_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_car = _has_table(db, 'caravan_audit_logs')
    has_dock = _has_table(db, 'dock_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'fr-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        factor = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('merchant')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not factor:
            continue
        pid = factor[0]
        car_bad = bool(
            has_car
            and db.execute(
                "SELECT 1 FROM caravan_audit_logs WHERE settlement=? AND status IN ('damaged','raided') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        dock_bad = bool(
            has_dock
            and db.execute(
                "SELECT 1 FROM dock_audit_logs WHERE settlement=? AND status<>'operational' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if car_bad else 0) + (20 if dock_bad else 0)
        tp = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if tp >= 68:
            status = 'clear'
        elif tp >= 42:
            status = 'congested'
        else:
            status = 'stalled'
        db.execute(
            '''INSERT INTO freight_audit_logs
               (settlement,factor,year,throughput_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, tp, status),
        )


def step(world, year):
    if not rules.get(world.db, 'freight-audits-enabled'):
        return
    _step_freight_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, tp, status in page_rows(
        db,
        '''SELECT id,settlement,factor,year,throughput_pct,status
           FROM freight_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Freight #{aid} site #{site} factor #{pid} yr {yr} '
            f'[{status}] | throughput {tp}%'
        )
