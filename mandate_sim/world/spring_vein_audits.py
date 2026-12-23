"""Subterranean spirit-vein pressure and spring purity audits.

Implements Sections 011, 023, and 070 of the Mandate of Eternity specification:
- Logs `spring_vein_audits` recording integer vein vitality percentage (`0..100`)
  and standing (`abundant`, `fading`, `exhausted`).
- Responds directly to `spring_audit_logs` low purity and `pollution_audit_logs`
  critical contamination.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE spring_vein_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    geomancer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    vitality_pct INTEGER NOT NULL CHECK(vitality_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('abundant','fading','exhausted'))
);
CREATE INDEX sv_al_by_site_yr ON spring_vein_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SpringVeinAuditEntry:
    """Compact summary of a subterranean spirit-vein audit."""
    vitality_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_spring_vein_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_sp = _has_table(db, 'spring_audit_logs')
    has_poll = _has_table(db, 'pollution_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'sv-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        geo = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND (people.realm>0 OR EXISTS(SELECT 1 FROM path_practitioners p WHERE p.person=people.id)) ORDER BY realm DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not geo:
            continue
        pid = geo[0]
        sp_low = bool(
            has_sp
            and db.execute(
                'SELECT 1 FROM spring_audit_logs WHERE settlement=? AND purity_pct<50 AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        p_crit = bool(
            has_poll
            and db.execute(
                "SELECT 1 FROM pollution_audit_logs WHERE settlement=? AND status='critical' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if sp_low else 0) + (20 if p_crit else 0)
        vit = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if vit >= 68:
            status = 'abundant'
        elif vit >= 42:
            status = 'fading'
        else:
            status = 'exhausted'
        db.execute(
            '''INSERT INTO spring_vein_audits
               (settlement,geomancer,year,vitality_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, vit, status),
        )


def step(world, year):
    if not rules.get(world.db, 'spring-vein-audits-enabled'):
        return
    _step_spring_vein_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, vit, status in page_rows(
        db,
        '''SELECT id,settlement,geomancer,year,vitality_pct,status
           FROM spring_vein_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'SpringVein #{aid} site #{site} geomancer #{pid} yr {yr} '
            f'[{status}] | vitality {vit}%'
        )
