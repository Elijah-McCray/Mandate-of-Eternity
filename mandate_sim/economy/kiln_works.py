"""Brick, tile, lime, and ceramic kiln works supplying construction and trade.

Implements Sections 021, 055, and 100 of the Mandate of Eternity specification:
- Settlement kiln works firing roof tiles, bricks, porcelain, or quicklime
- Fuel availability synergy with managed timber yards when present
- Firing quality, kiln integrity wear, revenue output, and spoilage incidents
- Paginated observer inspection for kiln works
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE kiln_works(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    product TEXT NOT NULL CHECK(product IN ('roof_tiles','bricks','celadon','quicklime','stoneware')),
    quality INTEGER NOT NULL DEFAULT 58 CHECK(quality BETWEEN 10 AND 100),
    integrity INTEGER NOT NULL DEFAULT 88 CHECK(integrity BETWEEN 0 AND 100),
    firings_total INTEGER NOT NULL DEFAULT 0,
    spoiled_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('firing','cooling','worn','closed'))
);
"""

PRODUCTS = ('roof_tiles', 'bricks', 'celadon', 'quicklime', 'stoneware')


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _fuel_bonus(db, settlement):
    """Fuel bonus.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'timber_yards'):
        return 0
    row = db.execute(
        '''SELECT grove_reserve FROM timber_yards
           WHERE settlement=? AND status='active' ''',
        (settlement,),
    ).fetchone()
    return 1 if (row and row[0] >= 40) else 0


def step_kilns(db, year, seed):
    """Open local kiln works and execute annual firing and repair cycles."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=70 AND e.treasury>=22
             AND NOT EXISTS (SELECT 1 FROM kiln_works k WHERE k.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'kiln-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        product = PRODUCTS[rng.randrange(len(PRODUCTS))]
        db.execute(
            '''INSERT OR IGNORE INTO kiln_works
               (settlement,opened_year,product,quality,integrity,status)
               VALUES(?,?,?,58,88,'firing')''',
            (site, year, product),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            quality,
            integrity,
            firings_total,
            spoiled_total,
            status
        FROM kiln_works WHERE status<>'closed' ORDER BY id'''
    ).fetchall()
    for kid, site, qual, integ, firings, spoiled, status in rows:
        rng = rng_for(seed, 'kiln-step', kid, year)
        if status == 'cooling':
            paid = bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                    (site,),
                ).rowcount
            )
            new_integ = min(100, integ + (14 if paid else 6))
            new_status = 'firing' if new_integ >= 55 else 'worn'
            db.execute(
                'UPDATE kiln_works SET integrity=?,status=? WHERE id=?',
                (new_integ, new_status, kid),
            )
            continue

        fuel = _fuel_bonus(db, site)
        spoil_chance = 10 if fuel else 18
        if rng.randrange(100) < spoil_chance:
            spoiled += 1
            new_integ = max(0, integ - 7)
        else:
            firings += 1
            qual = max(10, min(100, qual + int(rng.randrange(100) < (20 + fuel * 15))))
            rev = 2 + int(qual >= 75) + fuel
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (rev, site),
            )
            new_integ = max(0, integ - 4)

        if new_integ == 0:
            new_status = 'closed'
        elif new_integ < 30:
            new_status = 'cooling'
        elif new_integ < 50:
            new_status = 'worn'
        else:
            new_status = 'firing'
        db.execute(
            '''UPDATE kiln_works
               SET quality=?,integrity=?,firings_total=?,spoiled_total=?,status=?
               WHERE id=?''',
            (qual, new_integ, firings, spoiled, new_status, kid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'kiln-works-enabled'):
        return
    step_kilns(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for kid, site, yr, prod, qual, integ, firings, spoiled, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,product,quality,integrity,
                  firings_total,spoiled_total,status
           FROM kiln_works ORDER BY firings_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Kiln #{kid} site #{site} {prod} [{status}] | Q{qual} integ {integ}% '
            f'| {firings} firings, {spoiled} spoiled | opened {yr}'
        )
