"""Seasonal festival vitality and civic-morale observance audits.

Implements Sections 028, 053, and 078 of the Mandate of Eternity specification:
- Logs `festival_audit_logs` recording integer observance percentage (`0..100`)
  and civic standing (`vibrant`, `muted`, `cancelled`).
- Responds directly to `music_performances` activity and
  `charity_audit_logs` exhausted funds.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE festival_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    curator INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    observance_pct INTEGER NOT NULL CHECK(observance_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('vibrant','muted','cancelled'))
);
CREATE INDEX fs_al_by_site_yr ON festival_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class FestivalAuditEntry:
    """Compact summary of a seasonal festival observance audit."""
    observance_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_festival_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_mus = _has_table(db, 'music_performances')
    has_ch = _has_table(db, 'charity_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'fest-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        cur = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not cur:
            continue
        pid = cur[0]
        mus_ok = bool(
            has_mus
            and db.execute(
                'SELECT 1 FROM music_performances WHERE settlement=? LIMIT 1',
                (site_id,),
            ).fetchone()
        )
        ch_exh = bool(
            has_ch
            and db.execute(
                "SELECT 1 FROM charity_audit_logs WHERE settlement=? AND status='exhausted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        obs = max(5, min(100, 82 + (10 if mus_ok else 0) - (26 if ch_exh else 0) - rng.randrange(20)))
        if obs >= 68:
            status = 'vibrant'
        elif obs >= 42:
            status = 'muted'
        else:
            status = 'cancelled'
        db.execute(
            '''INSERT INTO festival_audit_logs
               (settlement,curator,year,observance_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, obs, status),
        )


def step(world, year):
    if not rules.get(world.db, 'festival-audits-enabled'):
        return
    _step_festival_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, obs, status in page_rows(
        db,
        '''SELECT id,settlement,curator,year,observance_pct,status
           FROM festival_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'FestivalAudit #{aid} site #{site} curator #{pid} yr {yr} '
            f'[{status}] | observance {obs}%'
        )
