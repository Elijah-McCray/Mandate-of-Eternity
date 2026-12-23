"""Sect spirit-herb terrace vitality and blight containment audits.

Implements Sections 023, 055, and 099 of the Mandate of Eternity specification:
- Logs `herb_garden_audits` recording integer vitality percentage (`0..100`)
  and terrace standing (`lush`, `stressed`, `blighted`).
- Responds directly to `soil_audit_logs` depleted/blighted soil and
  `herb_curing_logs` damp-loss incidents.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE herb_garden_audits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    herbalist INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    vitality_pct INTEGER NOT NULL CHECK(vitality_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('lush','stressed','blighted'))
);
CREATE INDEX hg_al_by_site_yr ON herb_garden_audits(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class HerbGardenAuditEntry:
    """Compact summary of a spirit-herb terrace vitality audit."""
    vitality_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_herb_gardens(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_soil = _has_table(db, 'soil_audit_logs')
    has_herb = _has_table(db, 'herb_curing_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'hg-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        herb = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('farmer','healer')) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not herb:
            continue
        pid = herb[0]
        soil_bad = bool(
            has_soil
            and db.execute(
                "SELECT 1 FROM soil_audit_logs WHERE settlement=? AND status IN ('depleted','blighted') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        damp = bool(
            has_herb
            and db.execute(
                "SELECT 1 FROM herb_curing_logs WHERE settlement=? AND status='damp_loss' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (24 if soil_bad else 0) + (18 if damp else 0)
        vit = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if vit >= 68:
            status = 'lush'
        elif vit >= 42:
            status = 'stressed'
        else:
            status = 'blighted'
        db.execute(
            '''INSERT INTO herb_garden_audits
               (settlement,herbalist,year,vitality_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, vit, status),
        )


def step(world, year):
    if not rules.get(world.db, 'herb-garden-audits-enabled'):
        return
    _step_herb_gardens(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, vit, status in page_rows(
        db,
        '''SELECT id,settlement,herbalist,year,vitality_pct,status
           FROM herb_garden_audits
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'HerbGarden #{aid} site #{site} herbalist #{pid} yr {yr} '
            f'[{status}] | vitality {vit}%'
        )
