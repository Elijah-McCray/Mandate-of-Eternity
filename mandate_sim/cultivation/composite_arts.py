"""Composite multi-discipline arts, synergy scoring, and codification registry.

Implements Sections 67 and 87 of the Mandate of Eternity specification:
- Combines two distinct craft or cultivation disciplines into a composite art
  with explicit prerequisite mastery, synergy score, and practitioner count.
- Tracks codification status (`experimental` -> `practiced` -> `codified` -> `lost`).
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE composite_arts(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    primary_discipline TEXT NOT NULL,
    secondary_discipline TEXT NOT NULL,
    founded_year INTEGER NOT NULL,
    synergy_score INTEGER NOT NULL CHECK(synergy_score BETWEEN 0 AND 100),
    complexity INTEGER NOT NULL CHECK(complexity BETWEEN 1 AND 5),
    practitioners INTEGER NOT NULL DEFAULT 1 CHECK(practitioners>=0),
    status TEXT NOT NULL CHECK(status IN ('experimental','practiced','codified','lost')),
    UNIQUE(settlement,primary_discipline,secondary_discipline),
    CHECK(primary_discipline<>secondary_discipline)
);
CREATE INDEX comp_arts_by_status ON composite_arts(status,synergy_score DESC);
"""

DISCIPLINES = ('alchemy', 'talisman', 'formation', 'sword', 'medicine', 'body', 'music', 'scripture')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_composite(db, year, seed):
    """Synthesize composite arts at active settlements and advance codification."""
    sites = db.execute(
        'SELECT id FROM settlements WHERE population>=70 ORDER BY qi DESC,id LIMIT 10'
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'comp-art-new', site, year)
        if rng.randrange(100) >= 16:
            continue
        i = rng.randrange(len(DISCIPLINES))
        j = (i + 1 + rng.randrange(len(DISCIPLINES) - 1)) % len(DISCIPLINES)
        a, b = sorted((DISCIPLINES[i], DISCIPLINES[j]))
        syn = 42 + rng.randrange(44)
        if _has_table(db, 'formula_experiments') and a == 'alchemy':
            syn = min(100, syn + 8)
        if _has_table(db, 'formation_networks') and 'formation' in (a, b):
            syn = min(100, syn + 6)
        comp = 1 + (syn // 25)
        db.execute(
            '''INSERT OR IGNORE INTO composite_arts
               (settlement,primary_discipline,secondary_discipline,founded_year,
                synergy_score,complexity,practitioners,status)
               VALUES(?,?,?,?,?,?,1,'experimental')''',
            (site, a, b, year, syn, min(5, comp)),
        )

    rows = db.execute(
        '''SELECT id,synergy_score,practitioners,status
           FROM composite_arts WHERE status<>'lost' ORDER BY id'''
    ).fetchall()
    for cid, syn, pract, status in rows:
        rng = rng_for(seed, 'comp-art-step', cid, year)
        if rng.randrange(100) < (46 + syn // 4):
            pract = min(30, pract + 1)
            syn = min(100, syn + int(rng.randrange(100) < 25))
        elif pract > 0 and rng.randrange(100) < 18:
            pract -= 1
        if pract == 0:
            new_status = 'lost'
        elif pract >= 6 and syn >= 72:
            new_status = 'codified'
        elif pract >= 3:
            new_status = 'practiced'
        else:
            new_status = 'experimental'
        db.execute(
            'UPDATE composite_arts SET synergy_score=?,practitioners=?,status=? WHERE id=?',
            (syn, pract, new_status, cid),
        )


def step(world, year):
    if not rules.get(world.db, 'composite-arts-enabled'):
        return
    step_composite(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for cid, site, a, b, yr, syn, comp, pract, status in page_rows(
        db,
        '''SELECT id,settlement,primary_discipline,secondary_discipline,founded_year,
                  synergy_score,complexity,practitioners,status
           FROM composite_arts ORDER BY synergy_score DESC,practitioners DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Art #{cid} site #{site} {a}+{b} [{status}] '
            f'| syn {syn}% C{comp} | {pract} pract | yr {yr}'
        )
