"""Spatial custody vaults, environmental preservation, and anti-spoilage seals.

Implements Section 80 of the Mandate of Eternity specification:
- Settlement preservation vaults (`dry_cellar`, `cold_crypt`, `jade_seal_room`)
  maintaining seal integrity, capacity, and preservation quality.
- Synergizes with `ice_houses` when installed for lower spoilage risk.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE custody_vaults(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    built_year INTEGER NOT NULL,
    vault_kind TEXT NOT NULL CHECK(vault_kind IN ('dry_cellar','cold_crypt','jade_seal_room')),
    capacity INTEGER NOT NULL DEFAULT 50 CHECK(capacity>0),
    stored_items INTEGER NOT NULL DEFAULT 0 CHECK(stored_items>=0),
    seal_integrity INTEGER NOT NULL DEFAULT 88 CHECK(seal_integrity BETWEEN 0 AND 100),
    preservation_grade INTEGER NOT NULL DEFAULT 75 CHECK(preservation_grade BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('sealed','worn','breached')),
    CHECK(stored_items<=capacity)
);
"""

VAULT_KINDS = ('dry_cellar', 'cold_crypt', 'jade_seal_room')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_vaults(db, year, seed):
    """Build settlement custody vaults and maintain environmental preservation seals."""
    sites = db.execute(
        '''SELECT s.id,e.treasury FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=75 AND e.treasury>=24
             AND NOT EXISTS (SELECT 1 FROM custody_vaults v WHERE v.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'custody-vault-new', site, year)
        if rng.randrange(100) >= 22:
            continue
        kind = VAULT_KINDS[rng.randrange(len(VAULT_KINDS))]
        db.execute(
            '''INSERT OR IGNORE INTO custody_vaults
               (settlement,built_year,vault_kind,capacity,stored_items,seal_integrity,preservation_grade,status)
               VALUES(?,?,?,50,0,88,75,'sealed')''',
            (site, year, kind),
        )

    rows = db.execute(
        '''SELECT id,settlement,vault_kind,capacity,seal_integrity,preservation_grade
           FROM custody_vaults WHERE status<>'breached' ORDER BY id'''
    ).fetchall()
    for vid, site, kind, cap, seal, grade in rows:
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        cold_bonus = 0
        if kind == 'cold_crypt' and _has_table(db, 'ice_houses'):
            if db.execute(
                "SELECT 1 FROM ice_houses WHERE settlement=? AND status='full' LIMIT 1",
                (site,),
            ).fetchone():
                cold_bonus = 4
        stored = 0
        if _has_table(db, 'material_lots'):
            stored = db.execute(
                "SELECT count(*) FROM material_lots WHERE current_site=? AND status<>'exhausted'",
                (site,),
            ).fetchone()[0]
        stored = min(cap, stored)
        new_seal = max(0, min(100, seal + (2 if paid else -4)))
        new_grade = max(0, min(100, (grade + new_seal) // 2 + cold_bonus))
        status = 'breached' if new_seal == 0 else ('worn' if new_seal < 40 else 'sealed')
        db.execute(
            '''UPDATE custody_vaults
               SET stored_items=?,seal_integrity=?,preservation_grade=?,status=?
               WHERE id=?''',
            (stored, new_seal, new_grade, status, vid),
        )


def step(world, year):
    if not rules.get(world.db, 'custody-vaults-enabled'):
        return
    step_vaults(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for vid, site, yr, kind, stored, cap, seal, grade, status in page_rows(
        db,
        '''SELECT id,settlement,built_year,vault_kind,stored_items,capacity,
                  seal_integrity,preservation_grade,status
           FROM custody_vaults ORDER BY preservation_grade DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Vault #{vid} site #{site} {kind} [{status}] | {stored}/{cap} lots '
            f'| seal {seal}% pres {grade}% | built {yr}'
        )
