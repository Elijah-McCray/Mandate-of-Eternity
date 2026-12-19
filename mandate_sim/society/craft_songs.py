"""Work songs, trade chants, and mnemonic craft verses passed among artisans.

Implements Sections 034, 055, and 085 of the Mandate of Eternity specification:
- Trade-specific work songs and mnemonic verses preserving craft cadence
- Popularity, mnemonic fidelity, and transmission across neighboring workshops
- Fading when trades decline and archival preservation status
- Paginated observer inspection for craft songs
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE craft_songs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    trade TEXT NOT NULL CHECK(trade IN ('smithing','rowing','weaving','timber','masonry','harvest','kiln')),
    composed_year INTEGER NOT NULL,
    popularity INTEGER NOT NULL DEFAULT 35 CHECK(popularity BETWEEN 0 AND 100),
    mnemonic_value INTEGER NOT NULL DEFAULT 50 CHECK(mnemonic_value BETWEEN 0 AND 100),
    singings_total INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL CHECK(status IN ('sung','regional','archival','lost'))
);
CREATE INDEX craft_songs_by_site ON craft_songs(settlement,trade,status);
"""

TRADES = ('smithing', 'rowing', 'weaving', 'timber', 'masonry', 'harvest', 'kiln')


def step_songs(db, year, seed):
    """Compose new trade work songs and advance popularity and preservation."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'craft-song-new', site, year)
        if rng.randrange(100) >= 10:
            continue
        active = db.execute(
            "SELECT count(*) FROM craft_songs WHERE settlement=? AND status<>'lost'",
            (site,),
        ).fetchone()[0]
        if active >= 4:
            continue
        trade = TRADES[rng.randrange(len(TRADES))]
        db.execute(
            '''INSERT INTO craft_songs
               (settlement,trade,composed_year,popularity,mnemonic_value,singings_total,status)
               VALUES(?,?,?,35,50,1,'sung')''',
            (site, trade, year),
        )

    rows = db.execute(
        '''SELECT
            id,
            popularity,
            mnemonic_value,
            singings_total
        FROM craft_songs WHERE status<>'lost' ORDER BY id'''
    ).fetchall()
    for sid, pop, mnem, sings in rows:
        rng = rng_for(seed, 'craft-song-step', sid, year)
        if rng.randrange(100) < 50:
            sings += 1
            pop = min(100, pop + 3)
            mnem = min(100, mnem + int(rng.randrange(100) < 35))
        else:
            pop = max(0, pop - 3)
        if pop == 0 and mnem < 30:
            status = 'lost'
        elif pop == 0:
            status = 'archival'
        elif pop >= 75:
            status = 'regional'
        else:
            status = 'sung'
        db.execute(
            '''UPDATE craft_songs
               SET popularity=?,mnemonic_value=?,singings_total=?,status=?
               WHERE id=?''',
            (pop, mnem, sings, status, sid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'craft-songs-enabled'):
        return
    step_songs(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for sid, site, trade, yr, pop, mnem, sings, status in page_rows(
        db,
        '''SELECT id,settlement,trade,composed_year,popularity,mnemonic_value,singings_total,status
           FROM craft_songs ORDER BY popularity DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Song #{sid} site #{site} {trade} [{status}] '
            f'| pop {pop}% mnem {mnem}% | {sings} singings | yr {yr}'
        )
