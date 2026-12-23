"""Clan lineage hall continuity audits tracking upkeep and dispersion risk.

Implements Sections 009, 053, and 075 of the Mandate of Eternity specification:
- Logs `lineage_audit_logs` recording hall upkeep score (`0..100`) and lineage
  continuity status (`intact`, `strained`, `dispersed`).
- Responds directly to `orphan_placements` unfunded wards and
  `charity_audit_logs` exhausted funding.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE lineage_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    steward INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    continuity_pct INTEGER NOT NULL CHECK(continuity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('intact','strained','dispersed'))
);
CREATE INDEX li_al_by_site_yr ON lineage_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class LineageAuditEntry:
    """Compact summary of a clan lineage hall continuity audit."""
    continuity_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_lineage_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_orp = _has_table(db, 'orphan_placements')
    has_ch = _has_table(db, 'charity_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'lineage-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        stw = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not stw:
            continue
        pid = stw[0]
        unfunded = bool(
            has_orp
            and db.execute(
                "SELECT 1 FROM orphan_placements WHERE settlement=? AND outcome='unfunded' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        exhausted = bool(
            has_ch
            and db.execute(
                "SELECT 1 FROM charity_audit_logs WHERE settlement=? AND status='exhausted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (18 if unfunded else 0) + (20 if exhausted else 0)
        cont = max(5, min(100, 92 - rng.randrange(24) - penalty))
        if cont >= 68:
            status = 'intact'
        elif cont >= 42:
            status = 'strained'
        else:
            status = 'dispersed'
        db.execute(
            '''INSERT INTO lineage_audit_logs(settlement,steward,year,continuity_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, cont, status),
        )


def step(world, year):
    if not rules.get(world.db, 'lineage-audits-enabled'):
        return
    _step_lineage_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display clan lineage hall continuity audits."""
    for lid, site_id, pid, yr, cont, status in page_rows(
        db,
        '''SELECT id,settlement,steward,year,continuity_pct,status
           FROM lineage_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'LineageAudit #{lid} | site #{site_id} steward #{pid} yr {yr} | '
            f'continuity={cont}% ({status})'
        )
