"""Scripture translation editions, dialect shifts, and fidelity drift ledgers.

Implements Sections 016, 047, and 102 of the Mandate of Eternity specification:
- Records `translation_editions` linking source manuscript copies
  (`physical_scriptorium_copies` when present) to target dialects.
- Tracks integer `fidelity_pct` and semantic drift (`clean`, `minor_drift`,
  `major_drift`) driven by translator comprehension and copy fidelity.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE translation_editions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    translator INTEGER NOT NULL REFERENCES people(id),
    source_copy_id INTEGER,
    year INTEGER NOT NULL,
    source_dialect TEXT NOT NULL CHECK(source_dialect IN ('archaic_high','imperial_std','river_vernacular','border_cant')),
    target_dialect TEXT NOT NULL CHECK(target_dialect IN ('archaic_high','imperial_std','river_vernacular','border_cant')),
    fidelity_pct INTEGER NOT NULL CHECK(fidelity_pct BETWEEN 1 AND 100),
    drift_status TEXT NOT NULL CHECK(drift_status IN ('clean','minor_drift','major_drift'))
);
CREATE INDEX te_by_site_yr ON translation_editions(settlement,year DESC,id DESC);
"""

DIALECTS = ('archaic_high', 'imperial_std', 'river_vernacular', 'border_cant')


@dataclass(frozen=True)
class TranslationEdition:
    """Compact summary of a translated scripture edition."""
    source_dialect: str
    target_dialect: str
    fidelity_pct: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_translations(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_copies = _has_table(db, 'physical_scriptorium_copies')
    for (site_id,) in sites:
        rng = rng_for(seed, 'translation-drift', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        scholar = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not scholar:
            continue
        pid, comp = scholar
        copy_id = None
        base_fidelity = 88
        if has_copies:
            row = db.execute(
                'SELECT id,fidelity_pct FROM physical_scriptorium_copies ORDER BY id DESC LIMIT 1',
            ).fetchone()
            if row:
                copy_id, base_fidelity = row
        src_idx = rng.randrange(len(DIALECTS))
        dst_idx = (src_idx + 1 + rng.randrange(len(DIALECTS) - 1)) % len(DIALECTS)
        penalty = rng.randrange(28) - min(18, comp // 5)
        fidelity = max(15, min(100, base_fidelity - max(0, penalty)))
        if fidelity >= 85:
            status = 'clean'
        elif fidelity >= 62:
            status = 'minor_drift'
        else:
            status = 'major_drift'
        db.execute(
            '''INSERT INTO translation_editions(settlement,translator,source_copy_id,year,source_dialect,target_dialect,fidelity_pct,drift_status)
               VALUES(?,?,?,?,?,?,?,?)''',
            (site_id, pid, copy_id, year, DIALECTS[src_idx], DIALECTS[dst_idx], fidelity, status),
        )


def step(world, year):
    if not rules.get(world.db, 'translation-drift-enabled'):
        return
    _step_translations(world.db, year, world.seed)


def inspect(db, page=1):
    """Display scripture translation editions and dialect drift."""
    for eid, site_id, pid, cid, yr, s_dial, t_dial, fid, status in page_rows(
        db,
        '''SELECT id,settlement,translator,source_copy_id,year,source_dialect,target_dialect,fidelity_pct,drift_status
           FROM translation_editions ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        src = f'copy #{cid}' if cid is not None else 'oral/unlinked'
        print(
            f'Translation #{eid} | site #{site_id} scholar #{pid} yr {yr} | '
            f'{src} {s_dial}->{t_dial} ({fid}% {status})'
        )
