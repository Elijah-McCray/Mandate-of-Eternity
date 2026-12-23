"""Spirit-beast pen health, feed adequacy, and blight outbreak audits.

Implements Sections 023, 054, and 100 of the Mandate of Eternity specification:
- Logs `beast_health_logs` recording integer herd vitality (`0..100`) and pen
  status (`healthy`, `underfed`, `outbreak`).
- Responds directly to `soil_audit_logs` blight and `granary_reserves`
  shortages.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE beast_health_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    keeper INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    vitality_pct INTEGER NOT NULL CHECK(vitality_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('healthy','underfed','outbreak'))
);
CREATE INDEX bh_al_by_site_yr ON beast_health_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class BeastHealthEntry:
    """Compact summary of a spirit-beast pen health audit."""
    vitality_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_beast_health(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_soil = _has_table(db, 'soil_audit_logs')
    has_gran = _has_table(db, 'granary_reserves')
    for (site_id,) in sites:
        rng = rng_for(seed, 'beast-health', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        keep = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not keep:
            continue
        pid = keep[0]
        blighted = bool(
            has_soil
            and db.execute(
                "SELECT 1 FROM soil_audit_logs WHERE settlement=? AND status='blighted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        empty = bool(
            has_gran
            and db.execute(
                "SELECT 1 FROM granary_reserves WHERE settlement=? AND status='empty' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        penalty = (22 if blighted else 0) + (20 if empty else 0)
        vit = max(5, min(100, 92 - rng.randrange(24) - penalty))
        if vit >= 68:
            status = 'healthy'
        elif vit >= 42:
            status = 'underfed'
        else:
            status = 'outbreak'
        db.execute(
            '''INSERT INTO beast_health_logs(settlement,keeper,year,vitality_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, vit, status),
        )


def step(world, year):
    if not rules.get(world.db, 'beast-health-audits-enabled'):
        return
    _step_beast_health(world.db, year, world.seed)


def inspect(db, page=1):
    """Display spirit-beast pen health and feed audits."""
    for bid, site_id, pid, yr, vit, status in page_rows(
        db,
        '''SELECT id,settlement,keeper,year,vitality_pct,status
           FROM beast_health_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'BeastHealth #{bid} | site #{site_id} keeper #{pid} yr {yr} | '
            f'vitality={vit}% ({status})'
        )
