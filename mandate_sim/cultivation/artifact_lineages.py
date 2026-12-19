"""Artifact forging lineages, alloy treatments and awakening milestones.

Implements Section 098 of the Mandate of Eternity specification:
- Master forging lineages with specialty form and material treatment methods
- Quality/resonance progression and spirit-awakening thresholds
- Lineage apprentice inheritance and forge-mark attribution
- Paginated observer queries for forging lineages and masterwork marks
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE forging_lineages(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    form TEXT NOT NULL CHECK(form IN ('blade','mirror','vessel','bell','seal','robe')),
    treatment TEXT NOT NULL CHECK(treatment IN (
        'folded_iron','star_quench','jade_inlay','spirit_lacquer','river_temper'
    )),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    founder INTEGER NOT NULL REFERENCES people(id),
    founded_year INTEGER NOT NULL,
    craft_bonus INTEGER NOT NULL CHECK(craft_bonus BETWEEN 1 AND 15),
    awakening_rate INTEGER NOT NULL CHECK(awakening_rate BETWEEN 5 AND 50),
    works_forged INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','dormant'))
);
CREATE INDEX forging_lin_by_site ON forging_lineages(settlement,status,id);
CREATE TABLE forged_masterworks(
    id INTEGER PRIMARY KEY,
    lineage INTEGER NOT NULL REFERENCES forging_lineages(id),
    smith INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    title TEXT NOT NULL,
    quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100),
    resonance INTEGER NOT NULL DEFAULT 10 CHECK(resonance BETWEEN 0 AND 100),
    awakened INTEGER NOT NULL DEFAULT 0 CHECK(awakened IN (0,1))
);
CREATE INDEX masterworks_by_lineage ON forged_masterworks(lineage,year DESC,id DESC);
"""


@dataclass(frozen=True)
class LineageTemplate:
    """Lineage template data and behavior."""
    prefix: str
    form: str
    treatment: str
    bonus: int
    awaken: int


TEMPLATES = (
    LineageTemplate('Hundred-Fold Edge', 'blade', 'folded_iron', 5, 14),
    LineageTemplate('Clear Pond Bronze', 'mirror', 'star_quench', 6, 18),
    LineageTemplate('Amber-Kiln Cauldron', 'vessel', 'spirit_lacquer', 4, 15),
    LineageTemplate('Deep Valley Chime', 'bell', 'river_temper', 5, 20),
    LineageTemplate('Ridge-Stone Stamp', 'seal', 'jade_inlay', 7, 16),
)


def found_and_forge(db, year, seed):
    """Establish forging lineages and occasionally produce named masterwork artifacts."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.ore,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=100 AND e.ore>=4 AND e.treasury>=30
           ORDER BY e.ore DESC,s.id LIMIT 6'''
    ).fetchall()
    forged = 0
    for site, ore, _treasury in sites:
        rng = rng_for(seed, 'forging-lin', site, year)
        if rng.randrange(100) >= 24:
            continue
        smith = db.execute(
            '''SELECT
                p.id,
                p.comprehension
            FROM people p JOIN professions f ON f.person=p.id
               WHERE p.home=? AND p.death IS NULL AND f.profession='artisan'
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (site,),
        ).fetchone()
        if not smith:
            continue
        sid, comp = smith
        lin = db.execute(
            '''SELECT
                id,
                name,
                craft_bonus,
                awakening_rate,
                works_forged
            FROM forging_lineages
               WHERE settlement=? AND status='active' ORDER BY id DESC LIMIT 1''',
            (site,),
        ).fetchone()
        if not lin:
            tpl = TEMPLATES[rng.randrange(len(TEMPLATES))]
            name = f'{tpl.prefix} (Site #{site})'
            if db.execute('SELECT 1 FROM forging_lineages WHERE name=?', (name,)).fetchone():
                continue
            lid = db.execute(
                '''INSERT INTO forging_lineages
                (name,form,treatment,settlement,founder,founded_year,craft_bonus,awakening_rate,works_forged,status)
                VALUES(?,?,?,?,?,?,?,?,0,'active')''',
                (name, tpl.form, tpl.treatment, site, sid, year, tpl.bonus, tpl.awaken),
            ).lastrowid
            lin = (lid, name, tpl.bonus, tpl.awaken, 0)
        lid, lname, bonus, awaken_rate, works = lin
        if ore < 3 or not db.execute(
            'UPDATE settlement_economy SET ore=ore-3,treasury=treasury-8 WHERE settlement=? AND ore>=3 AND treasury>=20',
            (site,),
        ).rowcount:
            continue
        quality = max(25, min(100, 35 + comp // 2 + bonus * 2 + rng.randrange(-8, 14)))
        res = max(10, min(100, 15 + quality // 3 + rng.randrange(0, 20)))
        awakened = int(quality >= 78 and rng.randrange(100) < awaken_rate)
        title = f'{lname.split(" (")[0]} #{works + 1}'
        mid = db.execute(
            '''INSERT INTO forged_masterworks
            (lineage,smith,settlement,year,title,quality,resonance,awakened)
            VALUES(?,?,?,?,?,?,?,?)''',
            (lid, sid, site, year, title, quality, res, awakened),
        ).lastrowid
        db.execute('UPDATE forging_lineages SET works_forged=works_forged+1 WHERE id=?', (lid,))
        if awakened:
            record(db, year, 'artifact_awakened', sid,
                   f'Masterwork {title} (#{mid}, Q{quality}) awakened in settlement #{site}')
        forged += 1
    return forged


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'artifact-lineages-enabled'):
        return
    found_and_forge(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,name,form,treatment,craft_bonus,awakening_rate,works_forged,status
                 FROM forging_lineages WHERE settlement=? ORDER BY id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,name,form,treatment,craft_bonus,awakening_rate,works_forged,status
                 FROM forging_lineages ORDER BY id DESC'''
        args = ()
    for lid, name, form, treat, bonus, awk, works, status in page_rows(db, sql, args, page):
        print(
            f'#{lid} {name} [{status}] | {form}/{treat} | +{bonus} craft '
            f'| {awk}% awaken | {works} works'
        )
