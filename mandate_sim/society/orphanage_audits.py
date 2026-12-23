"""Orphanage ward placement quality and caretaker sufficiency audits.

Implements Sections 010, 053, and 074 of the Mandate of Eternity specification:
- Logs `orphanage_audit_logs` recording integer care percentage (`0..100`)
  and hall standing (`supported`, `strained`, `neglected`).
- Responds directly to `charity_audit_logs` exhausted reserves and
  `orphan_placements` volume.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE orphanage_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    matron INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    care_pct INTEGER NOT NULL CHECK(care_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('supported','strained','neglected'))
);
CREATE INDEX op_al_by_site_yr ON orphanage_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class OrphanageAuditEntry:
    """Compact summary of an orphanage care sufficiency audit."""
    care_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_orphanage_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_ch = _has_table(db, 'charity_audit_logs')
    has_op = _has_table(db, 'orphan_placements')
    for (site_id,) in sites:
        rng = rng_for(seed, 'orph-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        mat = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not mat:
            continue
        pid = mat[0]
        ch_bad = bool(
            has_ch
            and db.execute(
                "SELECT 1 FROM charity_audit_logs WHERE settlement=? AND status='exhausted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        wards = 0
        if has_op:
            wards = db.execute(
                'SELECT count(*) FROM orphan_placements WHERE settlement=? AND year=?',
                (site_id, year),
            ).fetchone()[0]
        penalty = (24 if ch_bad else 0) + min(18, wards * 4)
        care = max(5, min(100, 90 - rng.randrange(22) - penalty))
        if care >= 68:
            status = 'supported'
        elif care >= 42:
            status = 'strained'
        else:
            status = 'neglected'
        db.execute(
            '''INSERT INTO orphanage_audit_logs
               (settlement,matron,year,care_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, care, status),
        )


def step(world, year):
    if not rules.get(world.db, 'orphanage-audits-enabled'):
        return
    _step_orphanage_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, care, status in page_rows(
        db,
        '''SELECT id,settlement,matron,year,care_pct,status
           FROM orphanage_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'OrphanageAudit #{aid} site #{site} matron #{pid} yr {yr} '
            f'[{status}] | care {care}%'
        )
