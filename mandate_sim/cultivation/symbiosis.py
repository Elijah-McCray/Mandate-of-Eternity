"""Seasonal seed dispersal and habitat benefits between wild beasts and herbs."""


SCHEMA = """
CREATE TABLE beast_herb_symbioses(
    settlement INTEGER NOT NULL,
    species TEXT NOT NULL,
    herb TEXT NOT NULL,
    year INTEGER NOT NULL,
    beast_population INTEGER NOT NULL CHECK(beast_population>=0),
    herb_before INTEGER NOT NULL CHECK(herb_before>=0),
    herb_capacity INTEGER NOT NULL CHECK(herb_capacity>0),
    herb_bonus INTEGER NOT NULL CHECK(herb_bonus>0),
    PRIMARY KEY(settlement,species,herb,year),
    FOREIGN KEY(settlement,species) REFERENCES spirit_habitats(settlement,species),
    FOREIGN KEY(settlement,herb) REFERENCES herb_patches(settlement,herb),
    CHECK(herb_before+herb_bonus<=herb_capacity)
);
CREATE TABLE symbiosis_recruitment(
    settlement INTEGER NOT NULL,
    species TEXT NOT NULL,
    herb TEXT NOT NULL,
    source_year INTEGER NOT NULL,
    year INTEGER NOT NULL CHECK(year=source_year+1),
    recruits INTEGER NOT NULL CHECK(recruits>0),
    PRIMARY KEY(settlement,species,herb,year),
    FOREIGN KEY(settlement,species,herb,source_year)
        REFERENCES beast_herb_symbioses(settlement,species,herb,year)
);
CREATE INDEX symbiosis_site_history ON beast_herb_symbioses(settlement,year DESC);
CREATE TABLE symbiosis_discipline_bonus(
    settlement INTEGER NOT NULL,
    species TEXT NOT NULL,
    herb TEXT NOT NULL,
    year INTEGER NOT NULL,
    beast INTEGER NOT NULL REFERENCES spirit_beasts(id),
    skill INTEGER NOT NULL CHECK(skill BETWEEN 40 AND 100),
    bonus INTEGER NOT NULL CHECK(bonus BETWEEN 1 AND 2),
    PRIMARY KEY(settlement,species,herb,year),
    FOREIGN KEY(settlement,species,herb,year)
        REFERENCES beast_herb_symbioses(settlement,species,herb,year)
);
"""

# Each species disperses one herb. Herb cover supports recruitment the next year.
PAIRS = {
    'Jade Stag': 'silverleaf',
    'Cloud Crane': 'red reed',
    'Amber Carp': 'red reed',
    'Glass Lynx': 'cloud moss',
}


def dispersal(db, year, site, herb, wild, capacity, base_growth):
    """Dispersal.

    Parameters: db, year, site, herb, wild, capacity, base_growth.
    """
    headroom = max(0, capacity - wild - base_growth)
    if not headroom:
        return 0
    total = 0
    for species, population, potential in db.execute('''SELECT
        species,
        population,
        potential
    FROM spirit_habitats WHERE settlement=? AND population>=5 ORDER BY species''', (site,)):
        if PAIRS.get(species) != herb:
            continue
        natural = min(3, max(0, population * 5 // potential))
        specialist = db.execute('''SELECT
            b.id,
            d.skill
        FROM spirit_beasts b
            JOIN beast_disciplines d ON d.beast=b.id
            WHERE b.settlement=? AND b.species=? AND b.passed IS NULL
              AND d.discipline IN ('seed steward','water steward') AND d.skill>=40
            ORDER BY d.skill DESC,b.id LIMIT 1''', (site, species)).fetchone()
        trained = min(2, specialist[1] // 40) if specialist else 0
        bonus = min(headroom, natural + trained)
        if not bonus:
            continue
        db.execute('''INSERT INTO beast_herb_symbioses VALUES(?,?,?,?,?,?,?,?)''',
                   (site, species, herb, year, population, wild + base_growth + total, capacity, bonus))
        applied = max(0, bonus - natural)
        if applied:
            db.execute('INSERT INTO symbiosis_discipline_bonus VALUES(?,?,?,?,?,?,?)',
                       (site, species, herb, year, specialist[0], specialist[1], applied))
        total += bonus
        headroom -= bonus
    return total


def recruitment(db, year, site, species, headroom):
    """Recruitment.

    Parameters: db, year, site, species, headroom.
    """
    rows = db.execute('''SELECT
        herb,
        herb_bonus
    FROM beast_herb_symbioses
        WHERE settlement=? AND species=? AND year=? ORDER BY herb''', (site, species, year - 1)).fetchall()
    gained = 0
    for herb, bonus in rows:
        extra = min(max(0, headroom - gained), bonus)
        if extra:
            db.execute('INSERT INTO symbiosis_recruitment VALUES(?,?,?,?,?,?)',
                       (site, species, herb, year - 1, year, extra))
            gained += extra
    return gained


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT s.year,s.species,s.herb,s.beast_population,s.herb_bonus,
            coalesce(r.recruits,0) FROM beast_herb_symbioses s
        LEFT JOIN symbiosis_recruitment r ON r.settlement=s.settlement AND r.species=s.species
            AND r.herb=s.herb AND r.source_year=s.year
        WHERE s.settlement=? ORDER BY s.year DESC,s.species LIMIT 16 OFFSET ?''',
                      (site, (page - 1) * 15)).fetchall()
    for year, species, herb, population, bonus, recruits in rows[:15]:
        print(f'{year} | {species} / {herb} | population {population} | herb growth +{bonus} '
              f'| next-year recruits recorded {recruits}')
    if len(rows) > 15:
        print(f'More symbiosis records on page {page+1}.')
