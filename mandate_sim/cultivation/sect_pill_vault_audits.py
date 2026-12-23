"""Sect medicinal pill vault sealing and potency-retention audits.

Implements Sections 021, 055, and 095 of the Mandate of Eternity specification:
- Logs `pill_vault_audits` recording integer retention percentage (`0..100`)
  and vault standing (`sealed`, `aging`, `spoiled`).
- Responds directly to `pill_audit_logs` tainted verdicts and
  `alchemy_audit_logs` hazardous furnace runs.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE pill_vault_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    apothecary INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    retention_pct INTEGER NOT NULL CHECK(retention_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('sealed','aging','spoiled'))
);
CREATE INDEX pv_al_by_site_yr ON pill_vault_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class PillVaultAuditEntry:
    """Compact summary of a sect pill vault potency-retention audit."""
    retention_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_pill_vaults(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_pa = _has_table(db, 'pill_audit_logs')
    has_aa = _has_table(db, 'alchemy_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'pv-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        ap = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('healer')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not ap:
            continue
        pid = ap[0]
        tainted = bool(
            has_pa
            and db.execute(
                "SELECT 1 FROM pill_audit_logs WHERE settlement=? AND verdict='tainted' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        haz = bool(
            has_aa
            and db.execute(
                "SELECT 1 FROM alchemy_audit_logs WHERE settlement=? AND status='hazardous' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if tainted else 0) + (20 if haz else 0)
        ret = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if ret >= 68:
            status = 'sealed'
        elif ret >= 42:
            status = 'aging'
        else:
            status = 'spoiled'
        db.execute(
            '''INSERT INTO pill_vault_audits
               (settlement,apothecary,year,retention_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, ret, status),
        )


def step(world, year):
    if not rules.get(world.db, 'pill-vault-audits-enabled'):
        return
    _step_pill_vaults(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, ret, status in page_rows(
        db,
        '''SELECT id,settlement,apothecary,year,retention_pct,status
           FROM pill_vault_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'PillVault #{aid} site #{site} apothecary #{pid} yr {yr} '
            f'[{status}] | retention {ret}%'
        )
