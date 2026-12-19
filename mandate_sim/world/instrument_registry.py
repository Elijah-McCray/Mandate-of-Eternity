"""Calibrated astronomical, geomantic, and weather observation instruments.

Implements Section 103 of the Mandate of Eternity specification:
- Tracks physical observation instruments (`armillary`, `compass_plate`,
  `sundial`, `rain_gauge`) with precision, wear, and calibration upkeep.
- High-precision instruments improve local `calibration_summaries` context.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE observatory_instruments(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    built_year INTEGER NOT NULL,
    instrument_kind TEXT NOT NULL CHECK(instrument_kind IN ('armillary','compass_plate','sundial','rain_gauge')),
    precision INTEGER NOT NULL DEFAULT 72 CHECK(precision BETWEEN 0 AND 100),
    condition INTEGER NOT NULL DEFAULT 90 CHECK(condition BETWEEN 0 AND 100),
    calibrations_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('calibrated','drifting','broken'))
);
CREATE INDEX obs_inst_by_site ON observatory_instruments(settlement,status,id DESC);
CREATE TABLE instrument_observations(
    id INTEGER PRIMARY KEY,
    instrument INTEGER NOT NULL REFERENCES observatory_instruments(id),
    year INTEGER NOT NULL,
    signal_kind TEXT NOT NULL CHECK(signal_kind IN ('celestial_phase','field_flow','solar_interval','rainfall_index')),
    subject_settlement INTEGER NOT NULL REFERENCES settlements(id),
    observed_value INTEGER NOT NULL CHECK(observed_value BETWEEN 0 AND 100),
    uncertainty INTEGER NOT NULL CHECK(uncertainty BETWEEN 1 AND 80),
    reference_kind TEXT NOT NULL CHECK(reference_kind IN ('calendar_record','geomantic_survey','climate_record')),
    outcome TEXT NOT NULL CHECK(outcome IN ('measured','noisy','failed')),
    UNIQUE(instrument,year)
);
CREATE INDEX instrument_observations_site ON instrument_observations(subject_settlement,year DESC,id DESC);
"""

KINDS = ('armillary', 'compass_plate', 'sundial', 'rain_gauge')


def _reference(db, site, year, kind):
    """Return a permitted recorded reference, never an observer-only query."""
    if kind == 'compass_plate':
        row = db.execute('''SELECT focus_fit FROM geomantic_surveys
            WHERE settlement=? AND year<=? ORDER BY year DESC LIMIT 1''', (site, year)).fetchone()
        return (row[0], 'geomantic_survey') if row else None
    if kind == 'rain_gauge':
        row = db.execute('SELECT moisture FROM town_climate WHERE settlement=?', (site,)).fetchone()
        return (row[0], 'climate_record') if row else None
    if kind == 'armillary':
        row = db.execute('''SELECT conjunction FROM sky_observations
            WHERE settlement=? AND year<=? ORDER BY year DESC LIMIT 1''', (site, year)).fetchone()
        return (row[0], 'calendar_record') if row else None
    row = db.execute('''SELECT clarity FROM sky_observations
        WHERE settlement=? AND year<=? ORDER BY year DESC LIMIT 1''', (site, year)).fetchone()
    return (row[0], 'calendar_record') if row else None


def _observe(db, iid, site, year, kind, precision, condition, seed):
    reference = _reference(db, site, year, kind)
    if not reference:
        return
    actual, reference_kind = reference
    rng = rng_for(seed, 'instrument-observation', iid, year)
    uncertainty = max(1, min(80, 100 - (precision * 2 + condition) // 3))
    failed = condition < 18 or rng.randrange(100) < max(0, 28 - precision // 4)
    if failed:
        outcome, observed = 'failed', max(0, min(100, actual + rng.randrange(-20, 21)))
    else:
        outcome = 'noisy' if uncertainty > 32 else 'measured'
        observed = max(0, min(100, actual + rng.randrange(-uncertainty, uncertainty + 1)))
    signal = {'armillary': 'celestial_phase', 'compass_plate': 'field_flow',
              'sundial': 'solar_interval', 'rain_gauge': 'rainfall_index'}[kind]
    db.execute('''INSERT OR IGNORE INTO instrument_observations
        (instrument,year,signal_kind,subject_settlement,observed_value,uncertainty,reference_kind,outcome)
        VALUES(?,?,?,?,?,?,?,?)''',
        (iid, year, signal, site, observed, uncertainty, reference_kind, outcome))


def step_instruments(db, year, seed):
    """Build settlement observation instruments and track wear and recalibration."""
    sites = db.execute(
        '''SELECT s.id,e.treasury FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=75 AND e.treasury>=24
             AND (SELECT count(*) FROM observatory_instruments o
                  WHERE o.settlement=s.id AND o.status<>'broken')<2
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'obs-inst-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        db.execute(
            '''INSERT INTO observatory_instruments
               (settlement,built_year,instrument_kind,precision,condition,status)
               VALUES(?,?,?,72,90,'calibrated')''',
            (site, year, kind),
        )

    rows = db.execute(
        '''SELECT id,settlement,precision,condition,calibrations_total
           FROM observatory_instruments WHERE status<>'broken' ORDER BY id'''
    ).fetchall()
    for iid, site, prec, cond, cals in rows:
        rng = rng_for(seed, 'obs-inst-step', iid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        new_cond = max(0, min(100, cond + (2 if paid else -4)))
        if paid and (prec < 65 or rng.randrange(100) < 28):
            new_prec = min(100, prec + 6)
            cals += 1
        else:
            new_prec = max(0, prec - (1 if paid else 4))
        status = 'broken' if new_cond == 0 else ('drifting' if new_prec < 45 else 'calibrated')
        db.execute(
            '''UPDATE observatory_instruments
               SET precision=?,condition=?,calibrations_total=?,status=?
               WHERE id=?''',
            (new_prec, new_cond, cals, status, iid),
        )
        _observe(db, iid, site, year,
                 db.execute('SELECT instrument_kind FROM observatory_instruments WHERE id=?', (iid,)).fetchone()[0],
                 new_prec, new_cond, seed)


def step(world, year):
    if not rules.get(world.db, 'instrument-registry-enabled'):
        return
    step_instruments(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for iid, site, yr, kind, prec, cond, cals, status in page_rows(
        db,
        '''SELECT id,settlement,built_year,instrument_kind,precision,condition,
                  calibrations_total,status
           FROM observatory_instruments ORDER BY precision DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Inst #{iid} site #{site} {kind} [{status}] | prec {prec}% cond {cond}% '
            f'| {cals} cals | built {yr}'
        )
    for oid, instrument, year, signal, site, value, uncertainty, reference, outcome in page_rows(
        db, '''SELECT id,instrument,year,signal_kind,subject_settlement,observed_value,uncertainty,reference_kind,outcome
               FROM instrument_observations ORDER BY year DESC,id DESC''', (), page):
        print(f'  Observation #{oid} inst #{instrument} yr {year} | {signal} at #{site}: '
              f'{value} +/-{uncertainty} ({outcome}; {reference})')
