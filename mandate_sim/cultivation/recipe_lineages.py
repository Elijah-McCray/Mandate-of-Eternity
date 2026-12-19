"""Versioned alchemy recipe lineages derived from recorded formula experiments.

Implements Section 95 of the Mandate of Eternity specification:
- Records acyclic recipe derivation lineages seeded from `formula_experiments`
  (`standard`, `refined`, `masterwork`).
- Tracks parent version references, revision depth, purity gain, and canonical
  adoption status without duplicating physical goods.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE alchemy_recipe_versions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    parent_version INTEGER REFERENCES alchemy_recipe_versions(id),
    source_experiment INTEGER REFERENCES formula_experiments(id),
    created_year INTEGER NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>=1),
    formula_kind TEXT NOT NULL,
    purity INTEGER NOT NULL CHECK(purity BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('draft','adopted','superseded'))
);
CREATE INDEX alc_rec_ver_by_site ON alchemy_recipe_versions(settlement,formula_kind,revision DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_lineages(db, year):
    """Promote strong formula_experiments into versioned alchemy recipe lineages."""
    if not _has_table(db, 'formula_experiments'):
        return
    exps = db.execute(
        '''SELECT id,settlement,formula_kind,purity
           FROM formula_experiments
           WHERE year=? AND grade IN ('standard','refined','masterwork')
           ORDER BY purity DESC,id LIMIT 12''',
        (year,),
    ).fetchall()
    for eid, site, kind, pur in exps:
        parent = db.execute(
            '''SELECT id,revision,purity FROM alchemy_recipe_versions
               WHERE settlement=? AND formula_kind=? AND status='adopted'
               ORDER BY revision DESC,id DESC LIMIT 1''',
            (site, kind),
        ).fetchone()
        if parent is not None and pur <= parent[2]:
            continue
        rev = (parent[1] + 1) if parent else 1
        if parent is not None:
            db.execute(
                "UPDATE alchemy_recipe_versions SET status='superseded' WHERE id=?",
                (parent[0],),
            )
        db.execute(
            '''INSERT INTO alchemy_recipe_versions
               (settlement,parent_version,source_experiment,created_year,revision,
                formula_kind,purity,status)
               VALUES(?,?,?,?,?,?,?,'adopted')''',
            (site, parent[0] if parent else None, eid, year, rev, kind, pur),
        )


def step(world, year):
    if not rules.get(world.db, 'recipe-lineages-enabled'):
        return
    step_lineages(world.db, year)


def inspect(db, page=1):
    for vid, site, par, eid, yr, rev, kind, pur, status in page_rows(
        db,
        '''SELECT id,settlement,parent_version,source_experiment,created_year,
                  revision,formula_kind,purity,status
           FROM alchemy_recipe_versions ORDER BY created_year DESC,purity DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Recipe #{vid} v{rev} (par #{par or "-"}) site #{site} {kind} [{status}] '
            f'| exp #{eid or "-"} | pur {pur}% | yr {yr}'
        )
