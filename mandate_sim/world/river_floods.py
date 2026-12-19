"""Seasonal river flooding, levee integrity, and silt-recovery tracking.

Implements Sections 017, 058, and 097 of the Mandate of Eternity specification:
- Annual hydrological watch over settlement floodplains
- Levee integrity wear, emergency reinforcement, and breach impact tracking
- Post-flood silt enrichment boosting recovery after moderate crests
- Paginated observer inspection for flood records
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE river_flood_events(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    crest_level INTEGER NOT NULL CHECK(crest_level BETWEEN 1 AND 5),
    levee_integrity INTEGER NOT NULL CHECK(levee_integrity BETWEEN 0 AND 100),
    silt_bonus INTEGER NOT NULL DEFAULT 0 CHECK(silt_bonus BETWEEN 0 AND 3),
    outcome TEXT NOT NULL CHECK(outcome IN ('contained','overtopped','breached','enriched'))
);
CREATE INDEX river_floods_by_site ON river_flood_events(settlement,year DESC,id DESC);
"""


def _has_table(db, name):
    """
     * Has table.
     *
     * Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _levee_bonus(db, settlement):
    """
     * Levee bonus.
     *
     * Parameters: db, settlement.
    """
    if not _has_table(db, 'irrigation_networks'):
        return 0
    row = db.execute(
        '''SELECT coalesce(max(max(0,condition-silt)),0) FROM irrigation_networks
           WHERE settlement=? AND status='active' ''',
        (settlement,),
    ).fetchone()
    eff = row[0] if row else 0
    return 18 if eff >= 65 else (8 if eff >= 35 else 0)


def step_floods(db, year, seed):
    """Evaluate annual flood crests, levee resistance, and settlement damage."""
    sites = db.execute(
        '''SELECT s.id,e.treasury FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           ORDER BY s.id LIMIT 24'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'river-flood', site, year)
        if rng.randrange(100) >= 14:
            continue
        crest = 1 + rng.randrange(5)
        base_levee = 50 + rng.randrange(35) + _levee_bonus(db, site)
        integrity = max(0, min(100, base_levee - crest * 11))
        silt = 0
        if integrity >= 45 and crest <= 2:
            outcome = 'enriched'
            silt = crest
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (silt, site),
            )
        elif integrity >= 30:
            outcome = 'contained'
        elif integrity >= 15:
            outcome = 'overtopped'
            db.execute(
                'UPDATE settlement_economy SET treasury=max(0,treasury-2) WHERE settlement=?',
                (site,),
            )
        else:
            outcome = 'breached'
            db.execute(
                'UPDATE settlement_economy SET treasury=max(0,treasury-5) WHERE settlement=?',
                (site,),
            )
        db.execute(
            '''INSERT INTO river_flood_events(settlement,year,crest_level,levee_integrity,silt_bonus,outcome)
               VALUES(?,?,?,?,?,?)''',
            (site, year, crest, integrity, silt, outcome),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'river-floods-enabled'):
        return
    step_floods(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for fid, site, yr, crest, levee, silt, outcome in page_rows(
        db,
        '''SELECT id,settlement,year,crest_level,levee_integrity,silt_bonus,outcome
           FROM river_flood_events ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Flood #{fid} site #{site} yr {yr} [{outcome}] | crest {crest}/5 '
            f'| levee {levee}% | silt +{silt}'
        )
