"""Divination forecast verification and observatory instrument drift logs.

Implements Sections 016, 022, and 103 of the Mandate of Eternity specification:
- Logs explicit `divination_logs` comparing predicted hazards (`weather_shift`,
  `route_danger`, `well_shortfall`, `clear_omen`) against real same-year state
  in `climate_year_states`, `caravan_escorts`, and `water_wells`.
- Tracks integer calibration accuracy (`hit`, `miss`, `ambiguous`) so observer
  queries can distinguish accurate instruments from drifted omens.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE divination_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    diviner INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    omen_kind TEXT NOT NULL CHECK(omen_kind IN ('weather_shift','route_danger','well_shortfall','clear_omen')),
    observed_signal TEXT NOT NULL CHECK(observed_signal IN ('weather_hazard','route_skirmish','well_alert','calm')),
    confidence_pct INTEGER NOT NULL CHECK(confidence_pct BETWEEN 1 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('hit','miss','ambiguous'))
);
CREATE INDEX dl_by_site_yr ON divination_logs(settlement,year DESC,id DESC);
"""

OMENS = ('weather_shift', 'route_danger', 'well_shortfall', 'clear_omen')
MATCH = {
    'weather_shift': 'weather_hazard',
    'route_danger': 'route_skirmish',
    'well_shortfall': 'well_alert',
    'clear_omen': 'calm',
}


@dataclass(frozen=True)
class DivinationRecord:
    """Compact summary of a verified divination reading."""
    omen_kind: str
    observed_signal: str
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _actual_signal(db, site_id, year, has_clim, has_esc, has_well):
    if has_esc and db.execute(
        "SELECT 1 FROM caravan_escorts WHERE origin_site=? AND year=? AND outcome='skirmish' LIMIT 1",
        (site_id, year),
    ).fetchone():
        return 'route_skirmish'
    if has_well and db.execute(
        "SELECT 1 FROM water_wells WHERE settlement=? AND status IN ('dry','contaminated')",
        (site_id,),
    ).fetchone():
        return 'well_alert'
    if has_clim and db.execute(
        "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime IN ('monsoon','frost','drought')",
        (site_id, year),
    ).fetchone():
        return 'weather_hazard'
    return 'calm'


def _step_divination(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_esc = _has_table(db, 'caravan_escorts')
    has_well = _has_table(db, 'water_wells')
    for (site_id,) in sites:
        rng = rng_for(seed, 'divination-log', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        diviner = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND (people.realm>0 OR EXISTS(SELECT 1 FROM path_practitioners p WHERE p.person=people.id)) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not diviner:
            continue
        pid, comp = diviner
        actual = _actual_signal(db, site_id, year, has_clim, has_esc, has_well)
        confidence = min(98, max(20, 35 + (comp // 2) + rng.randrange(20)))
        roll = rng.randrange(100)
        if roll < min(80, 30 + (comp // 2)):
            # Skillful reading matches observed signal
            omen = next(k for k, v in MATCH.items() if v == actual)
        else:
            omen = OMENS[rng.randrange(len(OMENS))]
        if MATCH[omen] == actual:
            outcome = 'hit'
        elif omen == 'clear_omen' and actual == 'weather_hazard' and confidence < 50:
            outcome = 'ambiguous'
        else:
            outcome = 'miss'
        db.execute(
            '''INSERT INTO divination_logs(settlement,diviner,year,omen_kind,observed_signal,confidence_pct,outcome)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, pid, year, omen, actual, confidence, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'divination-accuracy-enabled'):
        return
    _step_divination(world.db, year, world.seed)


def inspect(db, page=1):
    """Display divination readings and calibration outcomes."""
    for did, site_id, pid, yr, omen, obs, conf, out in page_rows(
        db,
        '''SELECT id,settlement,diviner,year,omen_kind,observed_signal,confidence_pct,outcome
           FROM divination_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Divination #{did} | site #{site_id} diviner #{pid} yr {yr} | '
            f'omen={omen} actual={obs} ({conf}% {out})'
        )
