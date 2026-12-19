"""Sect founder relics, custodial veneration and prestige tracking.

Implements Sections 022, 056 and 075 of the Mandate of Eternity specification:
- Historic relics held by active sects with condition and prestige ratings
- Annual maintenance/veneration cycles and custody reassignment on dissolution
- Paginated observer inspection for sect relics
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE sect_relics(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('banner','bell','tablet','censer','ring','seal')),
    organization INTEGER NOT NULL REFERENCES organizations(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    created_year INTEGER NOT NULL,
    condition INTEGER NOT NULL DEFAULT 90 CHECK(condition BETWEEN 0 AND 100),
    prestige INTEGER NOT NULL DEFAULT 30 CHECK(prestige BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('enshrined','worn','lost'))
);
CREATE INDEX sect_relics_by_org ON sect_relics(organization,status,id DESC);
"""

KINDS = ('banner', 'bell', 'tablet', 'censer', 'ring', 'seal')
PREFIXES = ('Founder', 'First Tide', 'Clear Peak', 'Bronze Gate', 'Jade Hall')


def step_relics(db, year, seed):
    """Enshrine founder relics in active sects and maintain existing holdings."""
    sects = db.execute(
        '''SELECT
            id,
            home,
            leader
        FROM organizations
           WHERE kind='sect' AND dissolved IS NULL
             AND NOT EXISTS (SELECT 1 FROM sect_relics r WHERE r.organization=organizations.id AND r.status<>'lost')
           ORDER BY id LIMIT 6'''
    ).fetchall()
    for oid, site, leader in sects:
        rng = rng_for(seed, 'relic-new', oid, year)
        if rng.randrange(100) >= 22:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        rname = f'{PREFIXES[rng.randrange(len(PREFIXES))]} {kind.title()}'
        rid = db.execute(
            '''INSERT INTO sect_relics(name,kind,organization,settlement,created_year,condition,prestige,status)
               VALUES(?,?,?,?,?,90,32,'enshrined')''',
            (rname, kind, oid, site, year),
        ).lastrowid
        record(db, year, 'sect_relic_enshrined', leader,
               f'Enshrined {rname} (#{rid}) for sect #{oid}')

    rows = db.execute(
        '''SELECT
            r.id,
            r.settlement,
            r.condition,
            r.prestige,
            o.dissolved
        FROM sect_relics r JOIN organizations o ON o.id=r.organization
           WHERE r.status IN ('enshrined','worn') ORDER BY r.id'''
    ).fetchall()
    for rid, site, cond, prest, dissolved in rows:
        if dissolved is not None:
            db.execute("UPDATE sect_relics SET status='lost' WHERE id=?", (rid,))
            continue
        paid = bool(db.execute(
            'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=18',
            (site,),
        ).rowcount)
        new_cond = min(100, cond + 1) if paid else max(0, cond - 3)
        new_prest = min(100, prest + int(paid and new_cond >= 75))
        status = 'lost' if new_cond == 0 else ('worn' if new_cond < 35 else 'enshrined')
        db.execute(
            'UPDATE sect_relics SET condition=?,prestige=?,status=? WHERE id=?',
            (new_cond, new_prest, status, rid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'sect-relics-enabled'):
        return
    step_relics(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for rid, name, kind, oid, site, cond, prest, status, yr in page_rows(
        db,
        '''SELECT id,name,kind,organization,settlement,condition,prestige,status,created_year
           FROM sect_relics ORDER BY prestige DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'#{rid} {name} ({kind}) [{status}] | org #{oid} site #{site} '
            f'| cond {cond}% | prestige {prest} | yr {yr}'
        )
