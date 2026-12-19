"""Forecast calibration ledger comparing predictions against realized hazards.

Implements Section 103 of the Mandate of Eternity specification:
- Logs structured annual weather/hazard forecasts (drought, flood, fire) with
  explicit probability estimates (0..100).
- Resolves prior forecasts automatically against `drought_logs`,
  `river_flood_events`, and `forest_fire_logs`.
- Computes integer Brier-style squared error (0..10000) so observers can measure
  whether regional divination and observatories actually improve over time.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE calibrated_forecasts(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    issued_year INTEGER NOT NULL,
    target_year INTEGER NOT NULL,
    hazard_kind TEXT NOT NULL CHECK(hazard_kind IN ('drought','flood','wildfire')),
    predicted_prob INTEGER NOT NULL CHECK(predicted_prob BETWEEN 0 AND 100),
    realized INTEGER CHECK(realized IN (0,1)),
    squared_error INTEGER CHECK(squared_error BETWEEN 0 AND 10000),
    status TEXT NOT NULL CHECK(status IN ('pending','resolved')),
    UNIQUE(settlement,target_year,hazard_kind)
);
CREATE TABLE calibration_summaries(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    resolved_count INTEGER NOT NULL DEFAULT 0 CHECK(resolved_count>=0),
    mean_brier INTEGER NOT NULL DEFAULT 0 CHECK(mean_brier BETWEEN 0 AND 10000),
    last_updated_year INTEGER NOT NULL
);
CREATE INDEX cal_forecasts_by_target ON calibrated_forecasts(status,target_year,settlement);
"""

HAZARDS = ('drought', 'flood', 'wildfire')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _hazard_occurred(db, settlement, year, kind):
    if kind == 'drought' and _has_table(db, 'drought_logs'):
        return int(bool(db.execute(
            'SELECT 1 FROM drought_logs WHERE settlement=? AND year=? LIMIT 1',
            (settlement, year),
        ).fetchone()))
    if kind == 'flood' and _has_table(db, 'river_flood_events'):
        return int(bool(db.execute(
            'SELECT 1 FROM river_flood_events WHERE settlement=? AND year=? LIMIT 1',
            (settlement, year),
        ).fetchone()))
    if kind == 'wildfire' and _has_table(db, 'forest_fire_logs'):
        return int(bool(db.execute(
            'SELECT 1 FROM forest_fire_logs WHERE settlement=? AND year=? LIMIT 1',
            (settlement, year),
        ).fetchone()))
    return 0


def step_calibration(db, year, seed):
    """Resolve matured forecasts and issue next-year calibrated hazard forecasts."""
    due = db.execute(
        '''SELECT id,settlement,hazard_kind,predicted_prob
           FROM calibrated_forecasts
           WHERE status='pending' AND target_year<=?
           ORDER BY id''',
        (year,),
    ).fetchall()
    touched = set()
    for fid, site, kind, prob in due:
        realized = _hazard_occurred(db, site, year, kind)
        err = (prob - realized * 100) ** 2
        db.execute(
            '''UPDATE calibrated_forecasts
               SET realized=?,squared_error=?,status='resolved'
               WHERE id=?''',
            (realized, err, fid),
        )
        touched.add(site)

    for site in touched:
        row = db.execute(
            '''SELECT count(*),coalesce(avg(squared_error),0)
               FROM calibrated_forecasts
               WHERE settlement=? AND status='resolved' ''',
            (site,),
        ).fetchone()
        cnt = row[0] if row else 0
        mean_err = int(round(row[1])) if row else 0
        db.execute(
            '''INSERT INTO calibration_summaries(settlement,resolved_count,mean_brier,last_updated_year)
               VALUES(?,?,?,?)
               ON CONFLICT(settlement) DO UPDATE SET
                 resolved_count=excluded.resolved_count,
                 mean_brier=excluded.mean_brier,
                 last_updated_year=excluded.last_updated_year''',
            (site, cnt, mean_err, year),
        )

    sites = db.execute(
        'SELECT id FROM settlements WHERE population>=60 ORDER BY id LIMIT 12'
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'cal-forecast', site, year)
        kind = HAZARDS[rng.randrange(len(HAZARDS))]
        base = {'drought': 12, 'flood': 15, 'wildfire': 9}[kind]
        prob = max(2, min(90, base + rng.randint(-6, 18)))
        db.execute(
            '''INSERT OR IGNORE INTO calibrated_forecasts
               (settlement,issued_year,target_year,hazard_kind,predicted_prob,status)
               VALUES(?,?,?,?,?,'pending')''',
            (site, year, year + 1, kind, prob),
        )


def step(world, year):
    if not rules.get(world.db, 'forecast-calibration-enabled'):
        return
    step_calibration(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for site, cnt, brier, yr in page_rows(
        db,
        '''SELECT settlement,resolved_count,mean_brier,last_updated_year
           FROM calibration_summaries ORDER BY mean_brier ASC,resolved_count DESC''',
        (),
        page,
    ):
        print(
            f'Site #{site} | {cnt} resolved forecasts | mean Brier {brier}/10000 '
            f'| updated {yr}'
        )
