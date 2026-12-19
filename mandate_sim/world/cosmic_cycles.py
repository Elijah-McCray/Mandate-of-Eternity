"""Long celestial tides recorded as local spiritual-field pressure and recovery."""
from mandate_sim.world import fields

SCHEMA = """
CREATE TABLE cosmic_turnings(
    year INTEGER PRIMARY KEY, phase INTEGER NOT NULL CHECK(phase BETWEEN 0 AND 239),
    tide INTEGER NOT NULL CHECK(tide BETWEEN 0 AND 100), season TEXT NOT NULL
);
CREATE TABLE cosmic_local_effects(
    site INTEGER NOT NULL REFERENCES field_sources(site), year INTEGER NOT NULL REFERENCES cosmic_turnings(year),
    intensity INTEGER NOT NULL CHECK(intensity BETWEEN 0 AND 100),
    pressure INTEGER NOT NULL CHECK(pressure>=0), restoration INTEGER NOT NULL CHECK(restoration>=0),
    PRIMARY KEY(site,year)
);
"""


def step(db, year, seed):
    """Step.

    Parameters: db, year, seed.
    """
    fields.register(db, year)
    phase = (year + seed % 240) % 240
    tide = max(0, 100 - abs(phase - 120) * 100 // 120)
    season = 'rising' if phase < 90 else 'crest' if phase < 150 else 'falling' if phase < 210 else 'quiet'
    db.execute('INSERT INTO cosmic_turnings VALUES(?,?,?,?)', (year, phase, tide, season))
    for site, x, y in db.execute('SELECT id,x,y FROM settlements ORDER BY id').fetchall():
        offset = (x * 7 + y * 11) % 31 - 15
        intensity = max(0, min(100, tide + offset))
        pressure = max(0, intensity - 65) // 12
        restoration = max(0, 30 - intensity) // 15
        if not pressure and not restoration:
            continue
        db.execute('INSERT INTO cosmic_local_effects VALUES(?,?,?,?,?)',
                   (site, year, intensity, pressure, restoration))
        fields.flux(db, site, year, 'cosmic tide', year, pressure, 0, restoration)


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        e.year,
        t.season,
        t.phase,
        e.intensity,
        e.pressure,
        e.restoration
    FROM cosmic_local_effects e JOIN cosmic_turnings t ON t.year=e.year
        WHERE e.site=? ORDER BY e.year DESC LIMIT 16 OFFSET ?""", (site, (page - 1) * 15)).fetchall()
    for year, season, phase, intensity, pressure, restoration in rows[:15]:
        print(f'{year} | {season} phase {phase} | tide {intensity} | pressure {pressure} | restoration {restoration}')
    if len(rows) > 15:
        print(f'More records on page {page+1}.')
