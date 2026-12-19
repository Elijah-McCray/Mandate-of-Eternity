"""Independent scholarly academies, stipends and research publications.

Implements Sections 059, 069 and 093 of the Mandate of Eternity specification:
- Regional academies founded by prosperous settlements
- Funded scholar stipends, monograph publications, and reputation scoring
- Clean dormancy/closure when endowments run dry
- Paginated observer inspection for academies and publications
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE scholarly_academies(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    founder INTEGER NOT NULL REFERENCES people(id),
    founded_year INTEGER NOT NULL,
    endowment INTEGER NOT NULL DEFAULT 0 CHECK(endowment>=0),
    prestige INTEGER NOT NULL DEFAULT 20 CHECK(prestige BETWEEN 0 AND 100),
    publications INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','dormant'))
);
CREATE INDEX academies_by_site ON scholarly_academies(settlement,status,id);
CREATE TABLE academy_publications(
    id INTEGER PRIMARY KEY,
    academy INTEGER NOT NULL REFERENCES scholarly_academies(id),
    author INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    field TEXT NOT NULL CHECK(field IN (
        'history','natural_law','medicine','agriculture','craft','governance'
    )),
    title TEXT NOT NULL,
    quality INTEGER NOT NULL CHECK(quality BETWEEN 10 AND 100)
);
CREATE INDEX academy_pubs_by_id ON academy_publications(academy,year DESC,id DESC);
"""

FIELDS = ('history', 'natural_law', 'medicine', 'agriculture', 'craft', 'governance')
PREFIXES = ('Clear Water', 'Quiet Pine', 'River Terrace', 'Stone Bridge', 'Amber Leaf')


def step_academies(db, year, seed):
    """Found regional academies and publish annual scholarly monographs."""
    sites = db.execute(
        '''SELECT
            s.id,
            s.name,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=150 AND e.treasury>=60
             AND NOT EXISTS (SELECT 1 FROM scholarly_academies a
                             WHERE a.settlement=s.id AND a.status='active')
           ORDER BY e.treasury DESC,s.id LIMIT 4'''
    ).fetchall()
    for site, sname, _treas in sites:
        rng = rng_for(seed, 'academy-found', site, year)
        if rng.randrange(100) >= 16:
            continue
        founder = db.execute(
            '''SELECT p.id FROM people p LEFT JOIN academic_profiles a ON a.person=p.id
               WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=24
               ORDER BY coalesce(a.literacy,20)+p.comprehension DESC,p.id LIMIT 1''',
            (site, year),
        ).fetchone()
        if not founder:
            continue
        name = f'{PREFIXES[rng.randrange(len(PREFIXES))]} Academy of {sname.split(" (")[0]}'
        if db.execute('SELECT 1 FROM scholarly_academies WHERE name=?', (name,)).fetchone():
            continue
        if not db.execute(
            'UPDATE settlement_economy SET treasury=treasury-30 WHERE settlement=? AND treasury>=60',
            (site,),
        ).rowcount:
            continue
        aid = db.execute(
            '''INSERT INTO scholarly_academies
               (name,settlement,founder,founded_year,endowment,prestige,publications,status)
               VALUES(?,?,?,?,30,25,0,'active')''',
            (name, site, founder[0], year),
        ).lastrowid
        record(db, year, 'academy_founded', founder[0],
               f'Founded {name} (#{aid}) at settlement #{site}')

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            endowment,
            prestige,
            publications
        FROM scholarly_academies
           WHERE status='active' ORDER BY id'''
    ).fetchall()
    for aid, site, endow, prest, pubs in rows:
        rng = rng_for(seed, 'academy-step', aid, year)
        if endow < 3:
            if db.execute(
                'UPDATE settlement_economy SET treasury=treasury-10 WHERE settlement=? AND treasury>=35',
                (site,),
            ).rowcount:
                endow += 10
            else:
                db.execute(
                    "UPDATE scholarly_academies SET status='dormant',endowment=0 WHERE id=?", (aid,))
                continue
        endow -= 2
        if rng.randrange(100) < 40:
            author = db.execute(
                '''SELECT
                    p.id,
                    p.comprehension
                FROM people p
                   WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=20
                   ORDER BY p.comprehension DESC,p.id LIMIT 1''',
                (site, year),
            ).fetchone()
            if author:
                field = FIELDS[rng.randrange(len(FIELDS))]
                qual = max(20, min(100, 35 + author[1] // 2 + rng.randrange(-8, 15)))
                title = f'Treatise on {field.replace("_", " ").title()} ({year})'
                db.execute(
                    '''INSERT INTO academy_publications(academy,author,year,field,title,quality)
                       VALUES(?,?,?,?,?,?)''',
                    (aid, author[0], year, field, title, qual),
                )
                pubs += 1
                prest = min(100, prest + (2 if qual >= 65 else 1))
        db.execute(
            'UPDATE scholarly_academies SET endowment=?,prestige=?,publications=? WHERE id=?',
            (endow, prest, pubs, aid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'academies-enabled'):
        return
    step_academies(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for aid, name, site, endow, prest, pubs, status, yr in page_rows(
        db,
        '''SELECT id,name,settlement,endowment,prestige,publications,status,founded_year
           FROM scholarly_academies ORDER BY prestige DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'#{aid} {name} [{status}] | site #{site} | endow {endow} '
            f'| prestige {prest} | {pubs} pubs | yr {yr}'
        )
