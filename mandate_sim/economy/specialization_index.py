"""Settlement economic specialization profiles and comparative-advantage index.

Implements Section 058 of the Mandate of Eternity specification:
- Classifies each settlement's primary economic specialization (`agrarian`,
  `forestry`, `mining`, `artisan`, `mercantile`, `balanced`) from live
  installed registries (`herb_gardens`, `fish_ponds`, `timber_yards`,
  `quarry_sites`, `kiln_works`, `silk_looms`, `dye_works`, `paper_mills`,
  `market_transactions`).
- Persists historical profiles so observers can track structural shifts over time.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE specialization_profiles(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    agrarian_score INTEGER NOT NULL CHECK(agrarian_score>=0),
    forestry_score INTEGER NOT NULL CHECK(forestry_score>=0),
    mining_score INTEGER NOT NULL CHECK(mining_score>=0),
    artisan_score INTEGER NOT NULL CHECK(artisan_score>=0),
    mercantile_score INTEGER NOT NULL CHECK(mercantile_score>=0),
    dominant_sector TEXT NOT NULL CHECK(dominant_sector IN ('agrarian','forestry','mining','artisan','mercantile','balanced')),
    PRIMARY KEY(settlement,year)
);
CREATE INDEX spec_prof_by_year ON specialization_profiles(year DESC,dominant_sector);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _count(db, table, where, args):
    if not _has_table(db, table):
        return 0
    row = db.execute(f'SELECT count(*) FROM {table} WHERE {where}', args).fetchone()
    return row[0] if row else 0


def step_specialization(db, year):
    """Compute economic specialization profiles every 5 years."""
    if year % 5 != 0:
        return
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    for (site,) in sites:
        agr = (
            _count(db, 'herb_gardens', "settlement=? AND status IN ('thriving','active')", (site,)) * 12
            + _count(db, 'fish_ponds', "settlement=? AND status IN ('abundant','steady')", (site,)) * 10
            + _count(db, 'granary_ledgers', "settlement=? AND status='stocked'", (site,)) * 8
        )
        frs = _count(db, 'timber_yards', "settlement=? AND status='active'", (site,)) * 18
        min_s = (
            _count(db, 'quarry_sites', "settlement=? AND status='active'", (site,)) * 16
            + _count(db, 'mineral_veins', "settlement=? AND status='active'", (site,)) * 16
        )
        art = (
            _count(db, 'kiln_works', "settlement=? AND status='firing'", (site,)) * 10
            + _count(db, 'silk_looms', "settlement=? AND status='active'", (site,)) * 12
            + _count(db, 'dye_works', "settlement=? AND status='active'", (site,)) * 10
            + _count(db, 'paper_mills', "settlement=? AND status='active'", (site,)) * 10
        )
        mrc = (
            _count(db, 'market_transactions', 'seller_site=? AND year>=?', (site, max(0, year - 5))) * 8
            + _count(db, 'local_teahouses', "settlement=? AND status='open'", (site,)) * 8
            + _count(db, 'shrine_fairs', 'settlement=? AND year>=?', (site, max(0, year - 5))) * 6
        )

        sectors = {
            'agrarian': agr,
            'forestry': frs,
            'mining': min_s,
            'artisan': art,
            'mercantile': mrc,
        }
        top_name, top_val = max(sectors.items(), key=lambda kv: kv[1])
        dominant = top_name if top_val >= 12 else 'balanced'
        db.execute(
            '''INSERT INTO specialization_profiles
               (settlement,year,agrarian_score,forestry_score,mining_score,
                artisan_score,mercantile_score,dominant_sector)
               VALUES(?,?,?,?,?,?,?,?)
               ON CONFLICT(settlement,year) DO UPDATE SET
                 agrarian_score=excluded.agrarian_score,
                 forestry_score=excluded.forestry_score,
                 mining_score=excluded.mining_score,
                 artisan_score=excluded.artisan_score,
                 mercantile_score=excluded.mercantile_score,
                 dominant_sector=excluded.dominant_sector''',
            (site, year, agr, frs, min_s, art, mrc, dominant),
        )


def step(world, year):
    if not rules.get(world.db, 'specialization-index-enabled'):
        return
    step_specialization(world.db, year)


def inspect(db, page=1):
    for site, yr, agr, frs, min_s, art, mrc, dom in page_rows(
        db,
        '''SELECT settlement,year,agrarian_score,forestry_score,mining_score,
                  artisan_score,mercantile_score,dominant_sector
           FROM specialization_profiles ORDER BY year DESC,settlement''',
        (),
        page,
    ):
        print(
            f'Site #{site} yr {yr} [{dom}] | agr {agr} for {frs} min {min_s} '
            f'art {art} mrc {mrc}'
        )
