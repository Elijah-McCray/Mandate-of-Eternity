"""Sect scripture vault preservation and copy-lineage audits.

Implements Sections 016, 047, and 102 of the Mandate of Eternity specification:
- Logs `scripture_vault_audits` recording integer preservation percentage
  (`0..100`) and vault standing (`sealed`, `worn`, `compromised`).
- Responds directly to `archive_vault_audits` damaged volumes and
  `doctrine_audit_logs` schismatic drift.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE scripture_vault_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    librarian INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    preservation_pct INTEGER NOT NULL CHECK(preservation_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('sealed','worn','compromised'))
);
CREATE INDEX svt_al_by_site_yr ON scripture_vault_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ScriptureVaultAuditEntry:
    """Compact summary of a sect scripture vault preservation audit."""
    preservation_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_scripture_vaults(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_arch = _has_table(db, 'archive_vault_audits')
    has_doc = _has_table(db, 'doctrine_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'svt-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        lib = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not lib:
            continue
        pid = lib[0]
        dmg = bool(
            has_arch
            and db.execute(
                "SELECT 1 FROM archive_vault_audits WHERE settlement=? AND status='damaged' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        schis = bool(
            has_doc
            and db.execute(
                "SELECT 1 FROM doctrine_audit_logs WHERE settlement=? AND status='schismatic' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if dmg else 0) + (20 if schis else 0)
        pres = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if pres >= 68:
            status = 'sealed'
        elif pres >= 42:
            status = 'worn'
        else:
            status = 'compromised'
        db.execute(
            '''INSERT INTO scripture_vault_audits
               (settlement,librarian,year,preservation_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, pres, status),
        )


def step(world, year):
    if not rules.get(world.db, 'scripture-vault-audits-enabled'):
        return
    _step_scripture_vaults(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, pres, status in page_rows(
        db,
        '''SELECT id,settlement,librarian,year,preservation_pct,status
           FROM scripture_vault_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ScriptureVault #{aid} site #{site} librarian #{pid} yr {yr} '
            f'[{status}] | preservation {pres}%'
        )
