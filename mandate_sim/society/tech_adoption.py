"""Practical technology adoption and diffusion ledger across settlements.

Implements Section 78 of the Mandate of Eternity specification:
- Tracks discovery and gradual adoption of practical non-combat innovations
  (`water_wheel`, `movable_type`, `kiln_bellows`, `iron_plow`, `canal_lock`).
- Adoption rate depends on real local prerequisites (`paper_mills`,
  `kiln_works`, `irrigation_networks`, `reading_circles`).
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tech_adoptions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    tech_key TEXT NOT NULL CHECK(tech_key IN ('water_wheel','movable_type','kiln_bellows','iron_plow','canal_lock')),
    introduced_year INTEGER NOT NULL,
    adoption_pct INTEGER NOT NULL DEFAULT 15 CHECK(adoption_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('trial','spreading','standard','obsolete')),
    UNIQUE(settlement,tech_key)
);
CREATE INDEX tech_adopt_by_site ON tech_adoptions(settlement,status,tech_key);
"""

TECHS = ('water_wheel', 'movable_type', 'kiln_bellows', 'iron_plow', 'canal_lock')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _prereq_bonus(db, site, tech):
    if tech == 'movable_type':
        b = 0
        if _has_table(db, 'paper_mills') and db.execute(
            "SELECT 1 FROM paper_mills WHERE settlement=? AND status='active' LIMIT 1", (site,)
        ).fetchone():
            b += 6
        if _has_table(db, 'reading_circles') and db.execute(
            "SELECT 1 FROM reading_circles WHERE settlement=? AND status='active' LIMIT 1", (site,)
        ).fetchone():
            b += 5
        return b
    if tech == 'kiln_bellows' and _has_table(db, 'kiln_works'):
        return 8 if db.execute(
            "SELECT 1 FROM kiln_works WHERE settlement=? AND status='firing' LIMIT 1", (site,)
        ).fetchone() else 0
    if tech in ('water_wheel', 'canal_lock') and _has_table(db, 'irrigation_networks'):
        return 8 if db.execute(
            "SELECT 1 FROM irrigation_networks WHERE settlement=? AND status='active' LIMIT 1", (site,)
        ).fetchone() else 0
    return 3


def step_adoption(db, year, seed):
    """Introduce practical technologies and advance local adoption percentages."""
    sites = db.execute(
        'SELECT id FROM settlements WHERE population>=70 ORDER BY population DESC,id LIMIT 12'
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'tech-adopt-new', site, year)
        if rng.randrange(100) >= 16:
            continue
        tech = TECHS[rng.randrange(len(TECHS))]
        db.execute(
            '''INSERT OR IGNORE INTO tech_adoptions
               (settlement,tech_key,introduced_year,adoption_pct,status)
               VALUES(?,?,?,15,'trial')''',
            (site, tech, year),
        )

    rows = db.execute(
        '''SELECT id,settlement,tech_key,adoption_pct
           FROM tech_adoptions WHERE status IN ('trial','spreading') ORDER BY id'''
    ).fetchall()
    for tid, site, tech, pct in rows:
        rng = rng_for(seed, 'tech-adopt-step', tid, year)
        gain = 4 + _prereq_bonus(db, site, tech) + rng.randrange(5)
        new_pct = max(0, min(100, pct + gain))
        if new_pct >= 85:
            status = 'standard'
        elif new_pct >= 35:
            status = 'spreading'
        else:
            status = 'trial'
        db.execute(
            'UPDATE tech_adoptions SET adoption_pct=?,status=? WHERE id=?',
            (new_pct, status, tid),
        )


def step(world, year):
    if not rules.get(world.db, 'tech-adoption-enabled'):
        return
    step_adoption(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for tid, site, tech, yr, pct, status in page_rows(
        db,
        '''SELECT id,settlement,tech_key,introduced_year,adoption_pct,status
           FROM tech_adoptions ORDER BY adoption_pct DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Tech #{tid} site #{site} {tech} [{status}] | adopt {pct}% | intro {yr}'
        )
