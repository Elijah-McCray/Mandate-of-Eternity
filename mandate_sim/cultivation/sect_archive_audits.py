"""Sect archive vault preservation audits, damp damage, and restoration spend.

Implements Sections 007, 016, and 102 of the Mandate of Eternity specification:
- Logs `archive_vault_audits` tracking manuscript preservation status
  (`preserved`, `damp_risk`, `damaged`) and restoration coin spend.
- Escalates damp risk when local `climate_year_states` records monsoon humidity.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE archive_vault_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    archivist INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    volumes_checked INTEGER NOT NULL CHECK(volumes_checked>=1),
    restoration_spent INTEGER NOT NULL CHECK(restoration_spent>=0),
    status TEXT NOT NULL CHECK(status IN ('preserved','damp_risk','damaged'))
);
CREATE INDEX ava_by_site_yr ON archive_vault_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ArchiveAuditEntry:
    """Compact summary of an archive vault preservation audit."""
    volumes_checked: int
    restoration_spent: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_archive_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_copies = _has_table(db, 'physical_scriptorium_copies')
    for (site_id,) in sites:
        rng = rng_for(seed, 'archive-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        arch = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not arch:
            continue
        pid = arch[0]
        monsoon = bool(
            has_clim
            and db.execute(
                "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime='monsoon'",
                (site_id, year),
            ).fetchone()
        )
        base_vols = 12 + rng.randrange(28)
        if has_copies:
            cnt = db.execute('SELECT count(*) FROM physical_scriptorium_copies').fetchone()[0]
            base_vols = max(base_vols, min(120, cnt))
        roll = rng.randrange(100)
        if monsoon and roll < 38:
            status = 'damp_risk'
            spend = 6 + rng.randrange(10)
        elif roll < 18:
            status = 'damaged'
            spend = 10 + rng.randrange(14)
        else:
            status = 'preserved'
            spend = 2 + rng.randrange(5)
        db.execute(
            '''INSERT INTO archive_vault_audits(settlement,archivist,year,volumes_checked,restoration_spent,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, base_vols, spend, status),
        )


def step(world, year):
    if not rules.get(world.db, 'archive-audits-enabled'):
        return
    _step_archive_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display sect archive vault preservation audits."""
    for aid, site_id, pid, yr, vols, spend, status in page_rows(
        db,
        '''SELECT id,settlement,archivist,year,volumes_checked,restoration_spent,status
           FROM archive_vault_audits ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ArchiveAudit #{aid} | site #{site_id} archivist #{pid} yr {yr} | '
            f'vols={vols} coin={spend} ({status})'
        )
