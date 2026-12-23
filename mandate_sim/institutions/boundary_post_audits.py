"""Border post staffing, marker upkeep, and encroachment audits.

Implements Sections 026, 059, and 076 of the Mandate of Eternity specification:
- Logs `boundary_post_audits` recording integer readiness percentage (`0..100`)
  and post standing (`secure`, `strained`, `compromised`).
- Responds directly to `boundary_inspections` disputed/eroded markers and
  `watch_alarms` high-severity escalations.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE boundary_post_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    captain INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    readiness_pct INTEGER NOT NULL CHECK(readiness_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('secure','strained','compromised'))
);
CREATE INDEX bp_al_by_site_yr ON boundary_post_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class BoundaryPostAuditEntry:
    """Compact summary of a border post readiness audit."""
    readiness_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_boundary_posts(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_bi = _has_table(db, 'boundary_inspections')
    has_al = _has_table(db, 'watch_alarms')
    for (site_id,) in sites:
        rng = rng_for(seed, 'bp-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        cap = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not cap:
            continue
        pid = cap[0]
        bi_bad = bool(
            has_bi
            and db.execute(
                "SELECT 1 FROM boundary_inspections WHERE settlement=? AND status IN ('eroded','disputed') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        al_high = bool(
            has_al
            and db.execute(
                'SELECT 1 FROM watch_alarms WHERE settlement=? AND severity>=4 AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if bi_bad else 0) + (20 if al_high else 0)
        ready = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if ready >= 68:
            status = 'secure'
        elif ready >= 42:
            status = 'strained'
        else:
            status = 'compromised'
        db.execute(
            '''INSERT INTO boundary_post_audits
               (settlement,captain,year,readiness_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, ready, status),
        )


def step(world, year):
    if not rules.get(world.db, 'boundary-post-audits-enabled'):
        return
    _step_boundary_posts(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, ready, status in page_rows(
        db,
        '''SELECT id,settlement,captain,year,readiness_pct,status
           FROM boundary_post_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'BoundaryPost #{aid} site #{site} captain #{pid} yr {yr} '
            f'[{status}] | readiness {ready}%'
        )
