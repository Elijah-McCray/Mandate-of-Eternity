"""Longitudinal simulation quality metrics and composite domain scorecards.

Implements Section 032 of the Mandate of Eternity specification:
- Aggregates normalized 0..100 quality indexes annually across four pillars:
  cultivation safety, civic resilience, scientific calibration, and ledger integrity.
- Persists historical rollups so observers can track whether the simulated world
  is improving, stagnating, or degrading over multi-century runs.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE quality_scorecards(
    year INTEGER PRIMARY KEY,
    cultivation_score INTEGER NOT NULL CHECK(cultivation_score BETWEEN 0 AND 100),
    civic_score INTEGER NOT NULL CHECK(civic_score BETWEEN 0 AND 100),
    science_score INTEGER NOT NULL CHECK(science_score BETWEEN 0 AND 100),
    integrity_score INTEGER NOT NULL CHECK(integrity_score BETWEEN 0 AND 100),
    composite_score INTEGER NOT NULL CHECK(composite_score BETWEEN 0 AND 100),
    registries_sampled INTEGER NOT NULL CHECK(registries_sampled>=0)
);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _clamp(val):
    return max(0, min(100, int(round(val))))


def _cultivation_score(db):
    samples = []
    if _has_table(db, 'technique_manifests'):
        row = db.execute('SELECT avg(stability_score),count(*) FROM technique_manifests').fetchone()
        if row and row[1]:
            samples.append(row[0])
    if _has_table(db, 'breakthrough_assessments'):
        row = db.execute(
            "SELECT count(*),sum(CASE WHEN verdict='hazardous' THEN 1 ELSE 0 END) FROM breakthrough_assessments"
        ).fetchone()
        if row and row[0]:
            safe_pct = 100 * (row[0] - (row[1] or 0)) / row[0]
            samples.append(safe_pct)
    if _has_table(db, 'cognitive_profiles'):
        row = db.execute('SELECT avg(clarity),count(*) FROM cognitive_profiles').fetchone()
        if row and row[1]:
            samples.append(row[0])
    return (_clamp(sum(samples) / len(samples)) if samples else 50), len(samples)


def _civic_score(db):
    samples = []
    if _has_table(db, 'granary_ledgers'):
        row = db.execute(
            "SELECT count(*),sum(CASE WHEN status='stocked' THEN 1 ELSE 0 END) FROM granary_ledgers"
        ).fetchone()
        if row and row[0]:
            samples.append(100 * (row[1] or 0) / row[0])
    if _has_table(db, 'watch_garrisons'):
        row = db.execute(
            "SELECT avg(readiness),count(*) FROM watch_garrisons WHERE status<>'disbanded'"
        ).fetchone()
        if row and row[1]:
            samples.append(row[0])
    if _has_table(db, 'household_budgets'):
        row = db.execute(
            "SELECT count(*),sum(CASE WHEN solvency<>'distressed' THEN 1 ELSE 0 END) FROM household_budgets"
        ).fetchone()
        if row and row[0]:
            samples.append(100 * (row[1] or 0) / row[0])
    if _has_table(db, 'formation_networks'):
        row = db.execute(
            "SELECT avg(anchor_integrity),count(*) FROM formation_networks WHERE status<>'collapsed'"
        ).fetchone()
        if row and row[1]:
            samples.append(row[0])
    return (_clamp(sum(samples) / len(samples)) if samples else 50), len(samples)


def _science_score(db):
    samples = []
    if _has_table(db, 'formula_experiments'):
        row = db.execute('SELECT avg(purity),count(*) FROM formula_experiments').fetchone()
        if row and row[1]:
            samples.append(row[0])
    if _has_table(db, 'calibration_summaries'):
        row = db.execute('SELECT avg(mean_brier),count(*) FROM calibration_summaries').fetchone()
        if row and row[1]:
            # Convert Brier (0 best, 10000 worst) to 0..100 score.
            samples.append(max(0.0, 100.0 - (row[0] / 100.0)))
    if _has_table(db, 'archive_catalogs'):
        row = db.execute(
            "SELECT avg(accuracy),count(*) FROM archive_catalogs WHERE status<>'lost'"
        ).fetchone()
        if row and row[1]:
            samples.append(row[0])
    return (_clamp(sum(samples) / len(samples)) if samples else 50), len(samples)


def _integrity_score(db):
    samples = []
    if _has_table(db, 'integrity_snapshots'):
        row = db.execute(
            'SELECT violations_total FROM integrity_snapshots ORDER BY year DESC LIMIT 1'
        ).fetchone()
        if row is not None:
            samples.append(100 if row[0] == 0 else max(0, 100 - row[0] * 25))
    if _has_table(db, 'annual_replay_digests'):
        row = db.execute(
            'SELECT monotonic FROM annual_replay_digests ORDER BY year DESC LIMIT 1'
        ).fetchone()
        if row is not None:
            samples.append(100 if row[0] == 1 else 0)
    if _has_table(db, 'material_lots'):
        row = db.execute(
            '''SELECT count(*) FROM material_lots
               WHERE remaining_qty<>(initial_qty-consumed_qty-spoiled_qty)'''
        ).fetchone()
        samples.append(100 if (row and row[0] == 0) else 0)
    return (_clamp(sum(samples) / len(samples)) if samples else 100), len(samples)


def step_metrics(db, year):
    """Compute and store annual domain quality scorecard."""
    cult, c_n = _cultivation_score(db)
    civic, v_n = _civic_score(db)
    sci, s_n = _science_score(db)
    integ, i_n = _integrity_score(db)
    composite = _clamp((cult + civic + sci + integ) / 4.0)
    db.execute(
        '''INSERT INTO quality_scorecards
           (year,cultivation_score,civic_score,science_score,integrity_score,
            composite_score,registries_sampled)
           VALUES(?,?,?,?,?,?,?)
           ON CONFLICT(year) DO UPDATE SET
             cultivation_score=excluded.cultivation_score,
             civic_score=excluded.civic_score,
             science_score=excluded.science_score,
             integrity_score=excluded.integrity_score,
             composite_score=excluded.composite_score,
             registries_sampled=excluded.registries_sampled''',
        (year, cult, civic, sci, integ, composite, c_n + v_n + s_n + i_n),
    )


def step(world, year):
    if not rules.get(world.db, 'quality-metrics-enabled'):
        return
    step_metrics(world.db, year)


def inspect(db, page=1):
    for yr, cult, civic, sci, integ, comp, n in page_rows(
        db,
        '''SELECT year,cultivation_score,civic_score,science_score,integrity_score,
                  composite_score,registries_sampled
           FROM quality_scorecards ORDER BY year DESC''',
        (),
        page,
    ):
        print(
            f'Year {yr} | composite {comp}% ({n} src) '
            f'| cult {cult}% civic {civic}% sci {sci}% integ {integ}%'
        )
