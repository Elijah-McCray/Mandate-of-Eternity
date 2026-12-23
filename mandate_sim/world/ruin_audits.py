"""Ancient ruin perimeter integrity and excavation safety audits.

Implements Sections 024, 057, and 079 of the Mandate of Eternity specification:
- Logs `ruin_audit_logs` recording integer containment percentage (`0..100`)
  and ruin standing (`sealed`, `disturbed`, `unstable`).
- Responds directly to `site_audit_logs` weathering/compromised readings and
  active `ruin_expeditions` count.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ruin_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    warden INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    containment_pct INTEGER NOT NULL CHECK(containment_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('sealed','disturbed','unstable'))
);
CREATE INDEX rn_al_by_site_yr ON ruin_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class RuinAuditEntry:
    """Compact summary of an ancient ruin containment audit."""
    containment_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_ruin_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_site = _has_table(db, 'site_audit_logs')
    has_exp = _has_table(db, 'ruin_expeditions')
    for (site_id,) in sites:
        rng = rng_for(seed, 'ruin-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        warden = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not warden:
            continue
        pid = warden[0]
        weath = bool(
            has_site
            and db.execute(
                "SELECT 1 FROM site_audit_logs WHERE settlement=? AND status<>'stable' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        exp_cnt = 0
        if has_exp:
            exp_cnt = db.execute(
                'SELECT count(*) FROM ruin_expeditions WHERE settlement=? AND year=?',
                (site_id, year),
            ).fetchone()[0]
        penalty = (22 if weath else 0) + min(18, exp_cnt * 6)
        cont = max(5, min(100, 90 - rng.randrange(22) - penalty))
        if cont >= 68:
            status = 'sealed'
        elif cont >= 42:
            status = 'disturbed'
        else:
            status = 'unstable'
        db.execute(
            '''INSERT INTO ruin_audit_logs
               (settlement,warden,year,containment_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, cont, status),
        )


def step(world, year):
    if not rules.get(world.db, 'ruin-audits-enabled'):
        return
    _step_ruin_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, cont, status in page_rows(
        db,
        '''SELECT id,settlement,warden,year,containment_pct,status
           FROM ruin_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'RuinAudit #{aid} site #{site} warden #{pid} yr {yr} '
            f'[{status}] | containment {cont}%'
        )
