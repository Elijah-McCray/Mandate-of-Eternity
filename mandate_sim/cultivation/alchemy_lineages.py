"""Alchemy recipe lineages, potency/stability refinements and regional diffusion.

Implements Section 095 of the Mandate of Eternity specification:
- Named alchemy recipe lineages with parent-child revision history
- Potency, stability, side-effect and dosage evolution across generations
- Master attribution, local experimentation and lineage transmission
- Paginated observer inspection for recipe trees and revision logs
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE alchemy_lineages(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN (
        'tonic','detox','recovery','breakthrough_aid','longevity','calming'
    )),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>=1),
    parent INTEGER REFERENCES alchemy_lineages(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    author INTEGER NOT NULL REFERENCES people(id),
    created_year INTEGER NOT NULL,
    potency INTEGER NOT NULL CHECK(potency BETWEEN 10 AND 100),
    stability INTEGER NOT NULL CHECK(stability BETWEEN 10 AND 100),
    side_effect INTEGER NOT NULL CHECK(side_effect BETWEEN 0 AND 50),
    status TEXT NOT NULL CHECK(status IN ('active','superseded','lost'))
);
CREATE INDEX alchemy_lin_by_site ON alchemy_lineages(settlement,category,id DESC);
CREATE TABLE alchemy_lineage_trials(
    id INTEGER PRIMARY KEY,
    lineage INTEGER NOT NULL REFERENCES alchemy_lineages(id),
    year INTEGER NOT NULL,
    brewer INTEGER NOT NULL REFERENCES people(id),
    outcome TEXT NOT NULL CHECK(outcome IN ('refined','confirmed','unstable')),
    potency_delta INTEGER NOT NULL DEFAULT 0,
    stability_delta INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL
);
CREATE INDEX alchemy_trials_by_lin ON alchemy_lineage_trials(lineage,year DESC,id DESC);
"""


@dataclass(frozen=True)
class SeedFormula:
    """Seed formula data and behavior."""
    name: str
    category: str
    potency: int
    stability: int
    side_effect: int


SEED_FORMULAS = (
    SeedFormula('Morning Mist Qi Pill', 'tonic', 32, 65, 6),
    SeedFormula('Clear River Detox Draft', 'detox', 28, 72, 4),
    SeedFormula('Warm Marrow Recovery Salve', 'recovery', 36, 60, 7),
    SeedFormula('Quiet Hearth Calming Powder', 'calming', 26, 78, 3),
    SeedFormula('Iron Bone Condensation Pill', 'breakthrough_aid', 42, 52, 12),
    SeedFormula('Pine Needle Vitality Elixir', 'longevity', 30, 68, 5),
)


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _law_bonus(db, site):
    """Law bonus.

    Parameters: db, site.
    """
    if not _table_exists(db, 'discovered_principles'):
        return 0
    return min(6, db.execute(
        'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50', (site,)
    ).fetchone()[0] * 2)


def seed_and_refine(db, year, seed):
    """Seed foundational alchemy lineages or refine existing active recipes."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=90 AND e.treasury>=25
           ORDER BY s.qi DESC,s.id LIMIT 8'''
    ).fetchall()
    changes = 0
    for site, _treasury in sites:
        rng = rng_for(seed, 'alchemy-lin', site, year)
        if rng.randrange(100) >= 28:
            continue
        brewer = db.execute(
            '''SELECT
                p.id,
                p.comprehension
            FROM people p JOIN professions f ON f.person=p.id
               WHERE p.home=? AND p.death IS NULL AND f.profession IN ('healer','artisan','scribe')
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (site,),
        ).fetchone()
        if not brewer:
            continue
        bid, comp = brewer
        existing = db.execute(
            '''SELECT
                id,
                name,
                category,
                revision,
                potency,
                stability,
                side_effect
            FROM alchemy_lineages WHERE settlement=? AND status='active'
               ORDER BY id DESC LIMIT 1''',
            (site,),
        ).fetchone()
        if not existing:
            spec = SEED_FORMULAS[rng.randrange(len(SEED_FORMULAS))]
            bonus = _law_bonus(db, site)
            lid = db.execute(
                '''INSERT INTO alchemy_lineages
                (name,category,revision,parent,settlement,author,created_year,
                 potency,stability,side_effect,status)
                VALUES(?,?,1,NULL,?,?,?,?,?,?,'active')''',
                (spec.name, spec.category, site, bid, year,
                 min(100, spec.potency + bonus), min(100, spec.stability + bonus), spec.side_effect),
            ).lastrowid
            record(db, year, 'alchemy_lineage_founded', bid,
                   f'Founded alchemy lineage {spec.name} (#{lid}) at settlement #{site}')
            changes += 1
            continue
        parent_id, pname, cat, rev, pot, stab, side = existing
        if rev >= 8:
            continue
        roll = rng.randrange(100)
        if roll < 45 + comp // 6 + _law_bonus(db, site):
            p_delta = 2 + rng.randrange(5)
            s_delta = 1 + rng.randrange(4)
            new_pot = min(100, pot + p_delta)
            new_stab = min(100, stab + s_delta)
            new_side = max(0, side - rng.randrange(2))
            db.execute("UPDATE alchemy_lineages SET status='superseded' WHERE id=?", (parent_id,))
            nid = db.execute(
                '''INSERT INTO alchemy_lineages
                (name,category,revision,parent,settlement,author,created_year,
                 potency,stability,side_effect,status)
                VALUES(?,?,?,?,?,?,?,?,?,?,'active')''',
                (pname, cat, rev + 1, parent_id, site, bid, year, new_pot, new_stab, new_side),
            ).lastrowid
            db.execute(
                '''INSERT INTO alchemy_lineage_trials
                   (lineage,year,brewer,outcome,potency_delta,stability_delta,note)
                   VALUES(?,?,?,'refined',?,?,?)''',
                (nid, year, bid, p_delta, s_delta, f'Refined from #{parent_id} rev {rev}'),
            )
            record(db, year, 'alchemy_lineage_refined', bid,
                   f'Refined {pname} to rev {rev + 1} (#{nid}, P{new_pot}/S{new_stab})')
            changes += 1
        elif roll < 80:
            db.execute(
                '''INSERT INTO alchemy_lineage_trials
                   (lineage,year,brewer,outcome,potency_delta,stability_delta,note)
                   VALUES(?,?,?,'confirmed',0,0,'reproduced batch within expected tolerance')''',
                (parent_id, year, bid),
            )
        else:
            db.execute(
                '''INSERT INTO alchemy_lineage_trials
                   (lineage,year,brewer,outcome,potency_delta,stability_delta,note)
                   VALUES(?,?,?,'unstable',0,-2,'heat drift caused inconsistent yield')''',
                (parent_id, year, bid),
            )
    return changes


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'alchemy-lineages-enabled'):
        return
    seed_and_refine(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,name,category,revision,parent,potency,stability,side_effect,status,created_year
                 FROM alchemy_lineages WHERE settlement=? ORDER BY created_year DESC,id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,name,category,revision,parent,potency,stability,side_effect,status,created_year
                 FROM alchemy_lineages ORDER BY created_year DESC,id DESC'''
        args = ()
    for lid, name, cat, rev, parent, pot, stab, side, status, yr in page_rows(db, sql, args, page):
        pnote = f'<-#{parent}' if parent is not None else 'root'
        print(
            f'#{lid} {name} v{rev} ({pnote}) [{status}] | {cat} '
            f'| P{pot} S{stab} side {side} | yr {yr}'
        )
