"""Charity hall funding audits, aid parcel counts, and shortfall tracking.

Implements Sections 010, 053, and 073 of the Mandate of Eternity specification:
- Logs `charity_audit_logs` recording households served and hall funding status
  (`funded`, `stretched`, `exhausted`).
- Responds directly to `orphan_placements` unfunded wards and
  `clinic_supply_logs` depleted reserves.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE charity_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    almoner INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    households_aided INTEGER NOT NULL CHECK(households_aided>=0),
    status TEXT NOT NULL CHECK(status IN ('funded','stretched','exhausted'))
);
CREATE INDEX ch_al_by_site_yr ON charity_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class CharityAuditEntry:
    """Compact summary of a charity hall funding audit."""
    households_aided: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_charity_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_orp = _has_table(db, 'orphan_placements')
    has_cli = _has_table(db, 'clinic_supply_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'charity-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        alm = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not alm:
            continue
        pid = alm[0]
        unfunded = bool(
            has_orp
            and db.execute(
                "SELECT 1 FROM orphan_placements WHERE settlement=? AND outcome='unfunded' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        depleted = bool(
            has_cli
            and db.execute(
                "SELECT 1 FROM clinic_supply_logs WHERE settlement=? AND status='depleted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        if unfunded and depleted:
            aided = rng.randrange(4)
            status = 'exhausted'
        elif unfunded or depleted:
            aided = 4 + rng.randrange(10)
            status = 'stretched'
        else:
            aided = 10 + rng.randrange(20)
            status = 'funded'
        db.execute(
            '''INSERT INTO charity_audit_logs(settlement,almoner,year,households_aided,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, aided, status),
        )


def step(world, year):
    if not rules.get(world.db, 'charity-audits-enabled'):
        return
    _step_charity_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display charity hall funding audits and aid counts."""
    for cid, site_id, pid, yr, aided, status in page_rows(
        db,
        '''SELECT id,settlement,almoner,year,households_aided,status
           FROM charity_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'CharityAudit #{cid} | site #{site_id} almoner #{pid} yr {yr} | '
            f'aided={aided} ({status})'
        )
