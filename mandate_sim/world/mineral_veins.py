"""Surveyed mineral deposits, spirit-stone veins and extraction wear.

Implements Sections 020, 052 and 079 of the Mandate of Eternity specification:
- Surveyed veins of iron, copper, jade, slate, or low-grade spirit stone
- Richness, remaining reserve, extraction logging, and exhaustion transitions
- Paginated observer inspection for mineral veins
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.economy import material_provenance
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE mineral_veins(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    mineral TEXT NOT NULL CHECK(mineral IN ('iron','copper','jade','slate','spirit_stone')),
    richness INTEGER NOT NULL CHECK(richness BETWEEN 10 AND 100),
    reserve INTEGER NOT NULL DEFAULT 100 CHECK(reserve BETWEEN 0 AND 100),
    discovered_year INTEGER NOT NULL,
    extracted_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','low','exhausted'))
);
CREATE INDEX mineral_veins_by_site ON mineral_veins(settlement,status,id DESC);
"""

MINERALS = ('iron', 'copper', 'jade', 'slate', 'spirit_stone')


def step_veins(db, year, seed):
    """Discover new veins during settlement expansion and extract active reserves."""
    sites = db.execute(
        '''SELECT
            id,
            qi
        FROM settlements
           WHERE (SELECT count(*) FROM mineral_veins v
                  WHERE v.settlement=settlements.id AND v.status<>'exhausted')<3
           ORDER BY qi DESC,id'''
    ).fetchall()
    for site, qi in sites:
        rng = rng_for(seed, 'vein-disc', site, year)
        if rng.randrange(100) >= 16:
            continue
        mineral = MINERALS[rng.randrange(len(MINERALS))]
        richness = max(20, min(100, 35 + qi // 3 + rng.randrange(-10, 20)))
        vid = db.execute(
            '''INSERT INTO mineral_veins(settlement,mineral,richness,reserve,discovered_year,status)
               VALUES(?,?,?,100,?,'active')''',
            (site, mineral, richness, year),
        ).lastrowid
        record(db, year, 'mineral_vein_discovered', None,
               f'Discovered {mineral} vein #{vid} (richness {richness}) near settlement #{site}')

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            mineral,
            richness,
            reserve,
            extracted_total
        FROM mineral_veins WHERE status IN ('active','low') ORDER BY id'''
    ).fetchall()
    for vid, site, mineral, richness, reserve, ext in rows:
        if material_provenance.output_recorded(db,'mineral_veins',vid,year):
            continue
        rng = rng_for(seed, 'vein-ext', vid, year)
        take = min(reserve//2,1 + int(richness >= 60) + rng.randrange(2))
        new_res = max(0, reserve - take * 2)
        aggregate=0
        if take and mineral in ('iron', 'copper'):
            aggregate=db.execute('UPDATE settlement_economy SET ore=ore+1 WHERE settlement=?', (site,)).rowcount
        if take and mineral == 'spirit_stone':
            db.execute('UPDATE settlements SET qi=min(100,qi+1) WHERE id=?', (site,))
        status = 'exhausted' if new_res < 2 else ('low' if new_res < 25 else 'active')
        db.execute(
            'UPDATE mineral_veins SET reserve=?,extracted_total=?,status=? WHERE id=?',
            (new_res, ext + take, status, vid),
        )
        material_provenance.record_output(db,'mineral_veins',vid,site,year,
            'stone' if mineral=='slate' else 'ore',richness,take,aggregate_qty=aggregate,
            other_qty=take if mineral=='spirit_stone' else 0,
            detail=f'Actual {mineral} extraction; aggregate ore and specialist output allocated separately')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'mineral-veins-enabled'):
        return
    step_veins(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,settlement,mineral,richness,reserve,extracted_total,status,discovered_year
                 FROM mineral_veins WHERE settlement=? ORDER BY id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,settlement,mineral,richness,reserve,extracted_total,status,discovered_year
                 FROM mineral_veins ORDER BY id DESC'''
        args = ()
    for vid, s_id, min_n, rich, res, ext, status, yr in page_rows(db, sql, args, page):
        print(
            f'#{vid} site #{s_id} {min_n} [{status}] | rich {rich} res {res}% '
            f'| extracted {ext} | yr {yr}'
        )
