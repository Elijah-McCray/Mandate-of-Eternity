"""Cuisine, fine textiles, and musical instrument craft guild houses.

Implements Section 105 of the Mandate of Eternity specification:
- Models ordinary cultural craft houses (`culinary`, `embroidery`, `lutherie`)
  distinct from combat/cultivation professions.
- Pulls live synergies from `fish_ponds`, `silk_looms`, `dye_works`, and
  `shrine_fairs` to compute seasonal output quality and civic prestige.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE cultural_craft_houses(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    discipline TEXT NOT NULL CHECK(discipline IN ('culinary','embroidery','lutherie')),
    opened_year INTEGER NOT NULL,
    craft_quality INTEGER NOT NULL DEFAULT 58 CHECK(craft_quality BETWEEN 10 AND 100),
    prestige INTEGER NOT NULL DEFAULT 35 CHECK(prestige BETWEEN 0 AND 100),
    works_produced INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('flourishing','active','quiet','closed'))
);
CREATE INDEX cult_craft_by_site ON cultural_craft_houses(settlement,discipline,status);
"""

DISCIPLINES = ('culinary', 'embroidery', 'lutherie')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _synergy_bonus(db, site, disc, year):
    bonus = 0
    if disc == 'culinary' and _has_table(db, 'fish_ponds'):
        if db.execute(
            "SELECT 1 FROM fish_ponds WHERE settlement=? AND status IN ('abundant','steady') LIMIT 1",
            (site,),
        ).fetchone():
            bonus += 4
    elif disc == 'embroidery':
        if _has_table(db, 'silk_looms') and db.execute(
            "SELECT 1 FROM silk_looms WHERE settlement=? AND status='active' LIMIT 1", (site,)
        ).fetchone():
            bonus += 3
        if _has_table(db, 'dye_works') and db.execute(
            "SELECT 1 FROM dye_works WHERE settlement=? AND status='active' LIMIT 1", (site,)
        ).fetchone():
            bonus += 2
    elif disc == 'lutherie' and _has_table(db, 'timber_yards'):
        if db.execute(
            "SELECT 1 FROM timber_yards WHERE settlement=? AND status='active' LIMIT 1", (site,)
        ).fetchone():
            bonus += 4
    if _has_table(db, 'shrine_fairs') and db.execute(
        'SELECT 1 FROM shrine_fairs WHERE settlement=? AND year=? LIMIT 1', (site, year)
    ).fetchone():
        bonus += 3
    return bonus


def step_crafts(db, year, seed):
    """Open cultural craft houses and track seasonal output and prestige."""
    sites = db.execute(
        'SELECT id FROM settlements WHERE population>=65 ORDER BY population DESC,id LIMIT 12'
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'cult-craft-new', site, year)
        if rng.randrange(100) >= 18:
            continue
        disc = DISCIPLINES[rng.randrange(len(DISCIPLINES))]
        exists = db.execute(
            "SELECT 1 FROM cultural_craft_houses WHERE settlement=? AND discipline=? AND status<>'closed'",
            (site, disc),
        ).fetchone()
        if exists:
            continue
        db.execute(
            '''INSERT INTO cultural_craft_houses
               (settlement,discipline,opened_year,craft_quality,prestige,status)
               VALUES(?,?,?,58,35,'active')''',
            (site, disc, year),
        )

    rows = db.execute(
        '''SELECT id,settlement,discipline,craft_quality,prestige,works_produced
           FROM cultural_craft_houses WHERE status<>'closed' ORDER BY id'''
    ).fetchall()
    for hid, site, disc, qual, prest, works in rows:
        rng = rng_for(seed, 'cult-craft-step', hid, year)
        syn = _synergy_bonus(db, site, disc, year)
        if rng.randrange(100) < (52 + syn * 5):
            works += 1
            qual = max(10, min(100, qual + int(rng.randrange(100) < (25 + syn * 8))))
            prest = min(100, prest + 2 + int(syn >= 4))
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+1 WHERE settlement=?',
                (site,),
            )
        else:
            prest = max(0, prest - 2)
        if prest == 0:
            status = 'closed'
        elif prest < 25:
            status = 'quiet'
        elif prest >= 70 and qual >= 72:
            status = 'flourishing'
        else:
            status = 'active'
        db.execute(
            '''UPDATE cultural_craft_houses
               SET craft_quality=?,prestige=?,works_produced=?,status=?
               WHERE id=?''',
            (qual, prest, works, status, hid),
        )


def step(world, year):
    if not rules.get(world.db, 'cultural-crafts-enabled'):
        return
    step_crafts(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for hid, site, disc, yr, qual, prest, works, status in page_rows(
        db,
        '''SELECT id,settlement,discipline,opened_year,craft_quality,prestige,
                  works_produced,status
           FROM cultural_craft_houses ORDER BY prestige DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'House #{hid} site #{site} {disc} [{status}] | Q{qual} prest {prest}% '
            f'| {works} works | yr {yr}'
        )
