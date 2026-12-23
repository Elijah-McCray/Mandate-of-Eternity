"""Municipal granary seal inspections, pest loss audits, and stock integrity.

Implements Sections 020, 027, and 076 of the Mandate of Eternity specification:
- Logs `granary_audit_logs` checking `granary_reserves` stock condition,
  recording estimated spoilage units and audit status (`sound`,
  `spoilage_risk`, `shortfall`).
- Responds to `climate_year_states` monsoon humidity and empty reserve flags.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE granary_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    inspector INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    spoilage_units INTEGER NOT NULL CHECK(spoilage_units>=0),
    status TEXT NOT NULL CHECK(status IN ('sound','spoilage_risk','shortfall'))
);
CREATE INDEX gal_audit_by_site_yr ON granary_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class GranaryAuditEntry:
    """Compact summary of a municipal granary seal inspection."""
    spoilage_units: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_granary_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_granary = _has_table(db, 'granary_reserves')
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'granary-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        insp = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not insp:
            continue
        pid = insp[0]
        empty = bool(
            has_granary
            and db.execute(
                "SELECT 1 FROM granary_reserves WHERE settlement=? AND status='empty' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        monsoon = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='monsoon'",
                (site_id, year),
            ).fetchone()
        )
        if empty:
            status = 'shortfall'
            spoil = 0
        elif monsoon and rng.randrange(100) < 40:
            status = 'spoilage_risk'
            spoil = 3 + rng.randrange(12)
        else:
            status = 'sound'
            spoil = rng.randrange(3)
        db.execute(
            '''INSERT INTO granary_audit_logs(settlement,inspector,year,spoilage_units,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, spoil, status),
        )


def step(world, year):
    if not rules.get(world.db, 'granary-inspections-enabled'):
        return
    _step_granary_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display municipal granary seal inspections and spoilage audits."""
    for aid, site_id, pid, yr, spoil, status in page_rows(
        db,
        '''SELECT id,settlement,inspector,year,spoilage_units,status
           FROM granary_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'GranaryAudit #{aid} | site #{site_id} insp #{pid} yr {yr} | '
            f'spoil={spoil} ({status})'
        )
