"""Historical archive cataloging and record integrity audits.

Implements Sections 007, 059, and 081 of the Mandate of Eternity specification:
- Logs `archive_integrity_logs` recording integer catalog completeness
  (`0..100`) and record standing (`verified`, `incomplete`, `corrupted`).
- Responds directly to `archive_vault_audits` damage and `rumor_audit_logs`
  debunked claims.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE archive_integrity_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    archivist INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    integrity_pct INTEGER NOT NULL CHECK(integrity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('verified','incomplete','corrupted'))
);
CREATE INDEX ai_al_by_site_yr ON archive_integrity_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ArchiveIntegrityEntry:
    """Compact summary of a historical archive integrity audit."""
    integrity_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_archive_integrity(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_vault = _has_table(db, 'archive_vault_audits')
    has_rumor = _has_table(db, 'rumor_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'arch-integ', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        arch = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not arch:
            continue
        pid = arch[0]
        dmg = bool(
            has_vault
            and db.execute(
                "SELECT 1 FROM archive_vault_audits WHERE settlement=? AND status='damaged' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        debunk = bool(
            has_rumor
            and db.execute(
                "SELECT 1 FROM rumor_audit_logs WHERE settlement=? AND outcome='debunked' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        integ = max(5, min(100, 84 + (8 if debunk else 0) - (26 if dmg else 0) + rng.randrange(16) - 8))
        if integ >= 70:
            status = 'verified'
        elif integ >= 44:
            status = 'incomplete'
        else:
            status = 'corrupted'
        db.execute(
            '''INSERT INTO archive_integrity_logs(settlement,archivist,year,integrity_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, integ, status),
        )


def step(world, year):
    if not rules.get(world.db, 'archive-integrity-enabled'):
        return
    _step_archive_integrity(world.db, year, world.seed)


def inspect(db, page=1):
    """Display historical archive cataloging and integrity audits."""
    for aid, site_id, pid, yr, integ, status in page_rows(
        db,
        '''SELECT id,settlement,archivist,year,integrity_pct,status
           FROM archive_integrity_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ArchiveIntegrity #{aid} | site #{site_id} arch #{pid} yr {yr} | '
            f'integrity={integ}% ({status})'
        )
