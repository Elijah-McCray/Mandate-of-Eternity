"""Cultural performances and provisions drawn from commissioned goods."""
from mandate_sim.economy import production

SCHEMA = """
CREATE TABLE festival_arts(
    festival INTEGER NOT NULL REFERENCES festivals(id),
    lot INTEGER NOT NULL REFERENCES service_lots(id),
    quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100),
    benefit INTEGER NOT NULL CHECK(benefit BETWEEN 1 AND 4),
    PRIMARY KEY(festival,lot)
);
"""

PROGRAMS = {
    'harvest': ('preserved greens', 'reed broth', 'ritual drum'),
    'lantern': ('resonant flute', 'chime', 'festival tea'),
    'healers': ('cloud infusion', 'festival tea', 'ceremonial robe'),
    'artisans': ('embroidered sash', 'ceremonial robe', 'ritual drum'),
}


def stage(db, festival, site, kind, year):
    """Stage.

    Parameters: db, festival, site, kind, year.
    """
    from mandate_sim.society import creative_works

    benefit = 0
    for product in PROGRAMS.get(kind, ()):
        lot = db.execute("""SELECT
            id,
            quality
        FROM service_lots WHERE site=? AND product=?
            AND available>reserved AND created<=? AND expires>? ORDER BY quality DESC,expires,id LIMIT 1""",
                         (site, product, year, year)).fetchone()
        if not lot:
            continue
        identity, quality = lot
        if production.consume(db, identity, year, 'festival', festival, product):
            gain = 1 + quality // 34
            db.execute('INSERT INTO festival_arts VALUES(?,?,?,?)',
                       (festival, identity, quality, gain))
            benefit += gain
    return min(5, benefit) + creative_works.perform(db, festival, site, year)
