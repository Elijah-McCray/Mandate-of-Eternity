"""Spatial storage equipment installed in regional depots."""
from mandate_sim.economy import production

SCHEMA = """
CREATE TABLE depot_spatial_storage(
    settlement INTEGER NOT NULL REFERENCES regional_depots(settlement),
    year INTEGER NOT NULL,
    lot INTEGER NOT NULL REFERENCES service_lots(id),
    quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100),
    pollution INTEGER NOT NULL CHECK(pollution BETWEEN 0 AND 100),
    capacity INTEGER NOT NULL CHECK(capacity>=0),
    PRIMARY KEY(settlement,year)
);
"""


def equip(db, site, year):
    """Equip.

    Parameters: db, site, year.
    """
    row = db.execute("""SELECT l.id,l.quality,coalesce(f.pollution,0) FROM service_lots l
        LEFT JOIN field_sources f ON f.site=l.site WHERE l.site=? AND l.product='folded case'
          AND l.available>l.reserved AND l.created<=? AND l.expires>?
        ORDER BY l.quality DESC,l.expires,l.id LIMIT 1""", (site, year, year)).fetchone()
    if not row:
        return 0
    lot, quality, pollution = row
    if not production.consume(db, lot, year, 'spatial storage', site, 'depot capacity'):
        return 0
    capacity = max(0, quality - pollution) // 2
    db.execute('INSERT INTO depot_spatial_storage VALUES(?,?,?,?,?,?)',
               (site, year, lot, quality, pollution, capacity))
    return capacity


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        year,
        lot,
        quality,
        pollution,
        capacity
    FROM depot_spatial_storage
        WHERE settlement=? ORDER BY year DESC LIMIT 16 OFFSET ?""", (site, (page - 1) * 15)).fetchall()
    for year, lot, quality, pollution, capacity in rows[:15]:
        print(f'{year} | folded case lot #{lot} | quality {quality} | pollution {pollution} | capacity +{capacity}')
    if len(rows) > 15:
        print(f'More spatial storage records on page {page+1}.')
