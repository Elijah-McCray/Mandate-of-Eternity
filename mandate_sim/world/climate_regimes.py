"""Regional climate regime tracker derived from realized weather hazards.

Implements Section 52 of the Mandate of Eternity specification:
- Classifies each settlement's rolling multi-year climate regime (`temperate`,
  `arid`, `monsoon`, `harsh`) from recent `drought_logs`, `river_flood_events`,
  and `forest_fire_logs`.
- Exposes travel-difficulty and harvest-outlook indexes without mutating
  underlying weather histories.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE climate_regime_states(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    regime TEXT NOT NULL CHECK(regime IN ('temperate','arid','monsoon','harsh')),
    drought_hits INTEGER NOT NULL DEFAULT 0 CHECK(drought_hits>=0),
    flood_hits INTEGER NOT NULL DEFAULT 0 CHECK(flood_hits>=0),
    travel_risk INTEGER NOT NULL DEFAULT 10 CHECK(travel_risk BETWEEN 0 AND 100),
    harvest_outlook INTEGER NOT NULL DEFAULT 75 CHECK(harvest_outlook BETWEEN 0 AND 100),
    PRIMARY KEY(settlement,year)
);
CREATE INDEX climate_reg_by_year ON climate_regime_states(year DESC,regime);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_climate(db, year):
    """Evaluate rolling 10-year climate regimes every 2 years."""
    if year % 2 != 0:
        return
    since = max(0, year - 10)
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    for (site,) in sites:
        droughts = 0
        floods = 0
        fires = 0
        if _has_table(db, 'drought_logs'):
            droughts = db.execute(
                'SELECT count(*) FROM drought_logs WHERE settlement=? AND year>=?',
                (site, since),
            ).fetchone()[0]
        if _has_table(db, 'river_flood_events'):
            floods = db.execute(
                'SELECT count(*) FROM river_flood_events WHERE settlement=? AND year>=?',
                (site, since),
            ).fetchone()[0]
        if _has_table(db, 'forest_fire_logs'):
            fires = db.execute(
                'SELECT count(*) FROM forest_fire_logs WHERE settlement=? AND year>=?',
                (site, since),
            ).fetchone()[0]

        if droughts >= 2 and floods >= 2:
            regime = 'harsh'
        elif droughts >= 2 or fires >= 2:
            regime = 'arid'
        elif floods >= 2:
            regime = 'monsoon'
        else:
            regime = 'temperate'

        travel_risk = max(0, min(100, 10 + floods * 16 + droughts * 10 + fires * 14))
        outlook = max(10, min(100, 82 - droughts * 12 - floods * 8 - fires * 10))
        db.execute(
            '''INSERT INTO climate_regime_states
               (settlement,year,regime,drought_hits,flood_hits,travel_risk,harvest_outlook)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(settlement,year) DO UPDATE SET
                 regime=excluded.regime,
                 drought_hits=excluded.drought_hits,
                 flood_hits=excluded.flood_hits,
                 travel_risk=excluded.travel_risk,
                 harvest_outlook=excluded.harvest_outlook''',
            (site, year, regime, droughts, floods, travel_risk, outlook),
        )


def step(world, year):
    if not rules.get(world.db, 'climate-regimes-enabled'):
        return
    step_climate(world.db, year)


def inspect(db, page=1):
    for site, yr, reg, dr, fl, risk, out in page_rows(
        db,
        '''SELECT settlement,year,regime,drought_hits,flood_hits,travel_risk,harvest_outlook
           FROM climate_regime_states ORDER BY year DESC,travel_risk DESC,settlement''',
        (),
        page,
    ):
        print(
            f'Site #{site} yr {yr} [{reg}] | d={dr} f={fl} '
            f'| travel_risk {risk}% | harvest {out}%'
        )
