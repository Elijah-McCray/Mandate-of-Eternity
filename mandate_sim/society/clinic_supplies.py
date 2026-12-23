"""Settlement clinic medicinal supply audits and shortage tracking ledgers.

Implements Sections 010, 055, and 101 of the Mandate of Eternity specification:
- Logs `clinic_supply_logs` checking local medicinal reserve days and status
  (`stocked`, `low`, `depleted`).
- Responds directly to `herb_curing_logs` spoilage and `pill_audit_logs`
  tainted batches.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE clinic_supply_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    physician INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    reserve_days INTEGER NOT NULL CHECK(reserve_days>=0),
    status TEXT NOT NULL CHECK(status IN ('stocked','low','depleted'))
);
CREATE INDEX csl_clinic_by_site_yr ON clinic_supply_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ClinicSupplyEntry:
    """Compact summary of a clinic medicinal supply audit."""
    reserve_days: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_clinic_supplies(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_curing = _has_table(db, 'herb_curing_logs')
    has_pill = _has_table(db, 'pill_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'clinic-supply', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        doc = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('healer')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not doc:
            continue
        pid = doc[0]
        bad_herb = bool(
            has_curing
            and db.execute(
                "SELECT 1 FROM herb_curing_logs WHERE settlement=? AND status IN ('damp_loss','scorched') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        tainted = bool(
            has_pill
            and db.execute(
                "SELECT 1 FROM pill_audit_logs WHERE settlement=? AND verdict='tainted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        if bad_herb and tainted:
            days = rng.randrange(8)
            status = 'depleted'
        elif bad_herb or tainted:
            days = 10 + rng.randrange(18)
            status = 'low'
        else:
            days = 32 + rng.randrange(48)
            status = 'stocked'
        db.execute(
            '''INSERT INTO clinic_supply_logs(settlement,physician,year,reserve_days,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, days, status),
        )


def step(world, year):
    if not rules.get(world.db, 'clinic-supplies-enabled'):
        return
    _step_clinic_supplies(world.db, year, world.seed)


def inspect(db, page=1):
    """Display settlement clinic medicinal supply audits."""
    for cid, site_id, pid, yr, days, status in page_rows(
        db,
        '''SELECT id,settlement,physician,year,reserve_days,status
           FROM clinic_supply_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ClinicSupply #{cid} | site #{site_id} doc #{pid} yr {yr} | '
            f'days={days} ({status})'
        )
