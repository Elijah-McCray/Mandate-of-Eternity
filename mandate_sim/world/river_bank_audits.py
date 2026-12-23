"""River embankment erosion and flood-control stability audits.

Implements Sections 023, 052, and 076 of the Mandate of Eternity specification:
- Logs `river_bank_audits` recording integer stability percentage (`0..100`)
  and bank standing (`stable`, `eroding`, `breached`).
- Responds directly to `river_gauge_readings` flood-watch alerts and
  `levee_repair_logs` seeping or breached embankments.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE river_bank_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    engineer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    stability_pct INTEGER NOT NULL CHECK(stability_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('stable','eroding','breached'))
);
CREATE INDEX rb_al_by_site_yr ON river_bank_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class RiverBankAuditEntry:
    """Compact summary of a river embankment stability audit."""
    stability_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_river_banks(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_rg = _has_table(db, 'river_gauge_readings')
    has_lv = _has_table(db, 'levee_repair_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'rb-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        eng = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not eng:
            continue
        pid = eng[0]
        flood = bool(
            has_rg
            and db.execute(
                "SELECT 1 FROM river_gauge_readings WHERE settlement=? AND alert_status='flood_watch' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        lv_bad = bool(
            has_lv
            and db.execute(
                "SELECT 1 FROM levee_repair_logs WHERE settlement=? AND status IN ('seeping','breached') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if flood else 0) + (20 if lv_bad else 0)
        stab = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if stab >= 68:
            status = 'stable'
        elif stab >= 42:
            status = 'eroding'
        else:
            status = 'breached'
        db.execute(
            '''INSERT INTO river_bank_audits
               (settlement,engineer,year,stability_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, stab, status),
        )


def step(world, year):
    if not rules.get(world.db, 'river-bank-audits-enabled'):
        return
    _step_river_banks(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, stab, status in page_rows(
        db,
        '''SELECT id,settlement,engineer,year,stability_pct,status
           FROM river_bank_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'RiverBank #{aid} site #{site} engineer #{pid} yr {yr} '
            f'[{status}] | stability {stab}%'
        )
