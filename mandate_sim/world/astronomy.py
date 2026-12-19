"""Observatories, repeatable sky records, and locally calibrated forecasts."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE observatories(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    founded INTEGER NOT NULL,
    scholar INTEGER REFERENCES people(id),
    instrument_quality INTEGER NOT NULL CHECK(instrument_quality BETWEEN 0 AND 100),
    archive_quality INTEGER NOT NULL CHECK(archive_quality BETWEEN 0 AND 100),
    last_review INTEGER NOT NULL,
    condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100)
);
CREATE TABLE celestial_years(
    year INTEGER PRIMARY KEY,
    conjunction INTEGER NOT NULL CHECK(conjunction BETWEEN 0 AND 100),
    meteor_activity INTEGER NOT NULL CHECK(meteor_activity BETWEEN 0 AND 100),
    aurora INTEGER NOT NULL CHECK(aurora BETWEEN 0 AND 100),
    eclipse INTEGER NOT NULL CHECK(eclipse IN (0,1)),
    cycle_name TEXT NOT NULL
);
CREATE TABLE sky_observations(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    conjunction INTEGER NOT NULL,
    meteor_activity INTEGER NOT NULL,
    aurora INTEGER NOT NULL,
    eclipse INTEGER NOT NULL,
    clarity INTEGER NOT NULL CHECK(clarity BETWEEN 0 AND 100),
    recorder INTEGER REFERENCES people(id),
    PRIMARY KEY(settlement,year)
);
CREATE TABLE sky_forecasts(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    issued INTEGER NOT NULL,
    target_year INTEGER NOT NULL,
    expected_moisture INTEGER NOT NULL,
    expected_temperature INTEGER NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    basis_years INTEGER NOT NULL CHECK(basis_years BETWEEN 0 AND 5),
    conjunction INTEGER NOT NULL,
    resolved INTEGER,
    actual_moisture INTEGER,
    actual_temperature INTEGER,
    error INTEGER,
    PRIMARY KEY(settlement,target_year),
    CHECK((resolved IS NULL)=(actual_moisture IS NULL)),
    CHECK((resolved IS NULL)=(actual_temperature IS NULL))
);
CREATE INDEX sky_forecasts_due ON sky_forecasts(target_year,resolved);
CREATE TABLE forecast_decisions(
    settlement INTEGER NOT NULL,
    year INTEGER NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    expected_moisture INTEGER NOT NULL CHECK(expected_moisture BETWEEN 0 AND 100),
    prior_risk INTEGER NOT NULL CHECK(prior_risk BETWEEN 0 AND 100),
    adjusted_risk INTEGER NOT NULL CHECK(adjusted_risk BETWEEN 0 AND 100),
    PRIMARY KEY(settlement,year),
    FOREIGN KEY(settlement,year) REFERENCES dryland_reserves(settlement,year)
);
CREATE TABLE forecast_defense_decisions(
    defense INTEGER PRIMARY KEY REFERENCES civil_defenses(id),
    settlement INTEGER NOT NULL,
    target_year INTEGER NOT NULL,
    hazard TEXT NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 55 AND 100),
    expected_moisture INTEGER NOT NULL CHECK(expected_moisture BETWEEN 0 AND 100),
    expected_temperature INTEGER NOT NULL CHECK(expected_temperature BETWEEN 0 AND 100),
    risk_score INTEGER NOT NULL CHECK(risk_score>0),
    FOREIGN KEY(settlement,target_year) REFERENCES sky_forecasts(settlement,target_year)
);
"""


CYCLES = ((19, 'Jade Return'), (31, 'Twin Lanterns'), (47, 'Quiet Crossing'),
          (73, 'Long Meridian'), (101, 'Far Conjunction'))


def celestial(year, seed):
    """Return a deterministic fictional sky state derived only from world time and seed."""
    phase = (year + seed % 997) % 101
    conjunction = max(0, 100 - min(100, min(phase, 101 - phase) * 4))
    meteor = (year * 37 + seed * 11 + (year // 13) * 17) % 101
    aurora = max(0, (year * 19 + seed * 7) % 101 - 42)
    eclipse = int((year + seed % 29) % 29 == 0)
    cycle = next((name for period, name in CYCLES if year and year %
                 period == 0), 'Ordinary Turning')
    return conjunction, meteor, aurora, eclipse, cycle


def install(db, year):
    """Install.

    Parameters: db, year.
    """
    establish(db, year)


def establish(db, year):
    """Found modest observatories where scholarly capacity and civic means coexist."""
    candidates = db.execute('''SELECT s.id,s.population,e.treasury,
            coalesce((SELECT max(a.literacy+p.comprehension) FROM academic_profiles a
                JOIN people p ON p.id=a.person WHERE p.home=s.id AND p.death IS NULL),0),
            (SELECT p.id FROM academic_profiles a JOIN people p ON p.id=a.person
                WHERE p.home=s.id AND p.death IS NULL
                ORDER BY a.literacy+p.comprehension DESC,p.id LIMIT 1)
        FROM settlements s JOIN settlement_economy e ON e.settlement=s.id
        WHERE s.population>=180 AND s.shortage=0 AND e.treasury>=18
          AND NOT EXISTS(SELECT 1 FROM observatories o WHERE o.settlement=s.id)
        ORDER BY s.id''').fetchall()
    for site, population, treasury, scholarship, scholar in candidates:
        if scholarship < 105 or population < 260:
            continue
        if (site + year) % 7:
            continue
        paid = db.execute('''UPDATE settlement_economy SET treasury=treasury-18
            WHERE settlement=? AND treasury>=18''', (site,)).rowcount
        if not paid:
            continue
        quality = min(58, 22 + scholarship // 8 + population // 160)
        db.execute('''INSERT INTO observatories VALUES(?,?,?,?,?,?,100)''',
                   (site, year, scholar, quality, min(55, 15 + scholarship // 9), year))
        record(db, year, 'observatory_founded', scholar,
               f'Settlement #{site} founded an observatory with instrument quality {quality}')


def review(db, year, seed):
    """Review.

    Parameters: db, year, seed.
    """
    from mandate_sim.economy import labor_capacity

    state = celestial(year, seed)
    db.execute('INSERT OR IGNORE INTO celestial_years VALUES(?,?,?,?,?,?)', (year, *state))
    for site, condition, instrument, archive, scholar, moisture, temperature in db.execute('''SELECT
        o.settlement,
        o.condition,
        o.instrument_quality,
        o.archive_quality,
        o.scholar,
        c.moisture,
        c.temperature
    FROM observatories o
        JOIN town_climate c ON c.settlement=o.settlement
        WHERE o.last_review<? ORDER BY o.settlement''', (year,)).fetchall():
        conjunction, meteor, aurora, eclipse, _ = state
        _resolve_forecast(db, site, year)
        slots = labor_capacity.service_slots(db, year, (() if scholar is None else (scholar,)),
                                             'scholarly field service', 6)
        if not slots:
            db.execute('''UPDATE observatories SET condition=max(0,condition-1),last_review=?
                WHERE settlement=?''', (year, site))
            continue
        recorder = slots[0]
        terrain = db.execute('SELECT terrain FROM settlements WHERE id=?', (site,)).fetchone()[0]
        obstruction = 12 if terrain in ('forest', 'wetland') else 0
        clarity = max(0, min(100, condition + instrument // 2 - obstruction))
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
        ).fetchone():
            principles = db.execute(
                'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
                (site,),
            ).fetchone()[0]
            if principles:
                clarity = min(100, clarity + min(5, principles))
        db.execute('INSERT OR IGNORE INTO sky_observations VALUES(?,?,?,?,?,?,?,?)',
                   (site, year, conjunction, meteor, aurora, eclipse, clarity, recorder))
        if (conjunction >= 85 or eclipse) and clarity >= 70 and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'"
        ).fetchone():
            from mandate_sim.society import news
            label = 'eclipse' if eclipse else f'strong conjunction ({conjunction})'
            news.add_notice(db, year, site, 'discovery',
                            f'Observatory at settlement #{site} recorded {label} (clarity {clarity})',
                            witness=recorder, lifetime=5)
        labor_capacity.record_service(
            db, year, recorder, 'scholarly field service', 'sky observation', site)
        maintained = condition < 95 and db.execute('''UPDATE settlement_economy
            SET treasury=treasury-2,tools=tools-1 WHERE settlement=? AND treasury>=2 AND tools>=1''',
                                                   (site,)).rowcount
        repair = 5 if maintained else 0
        db.execute('''UPDATE observatories SET condition=min(100,max(0,condition-1)+?),last_review=?
            WHERE settlement=?''', (repair, year, site))
        _forecast(db, site, year, moisture, temperature, archive, conjunction)
    establish(db, year)


def _resolve_forecast(db, site, year):
    """Resolve forecast.

    Parameters: db, site, year.
    """
    row = db.execute('''SELECT
        f.expected_moisture,
        f.expected_temperature,
        c.moisture,
        c.temperature
    FROM sky_forecasts f JOIN town_climate c ON c.settlement=f.settlement
        WHERE f.settlement=? AND f.target_year=? AND f.resolved IS NULL''', (site, year)).fetchone()
    if not row:
        return
    expected_moisture, expected_temperature, actual_moisture, actual_temperature = row
    error = abs(expected_moisture - actual_moisture) + \
        abs(expected_temperature - actual_temperature)
    db.execute('''UPDATE sky_forecasts SET resolved=?,actual_moisture=?,actual_temperature=?,error=?
        WHERE settlement=? AND target_year=?''',
               (year, actual_moisture, actual_temperature, error, site, year))


def _forecast(db, site, year, moisture, temperature, archive, conjunction):
    """Forecast.

    Parameters: db, site, year, moisture, temperature, archive, conjunction.
    """
    history = db.execute('''SELECT
        moisture,
        temperature
    FROM climate_years
        WHERE settlement=? AND year<? ORDER BY year DESC LIMIT 5''', (site, year)).fetchall()
    observations = db.execute('''SELECT clarity FROM sky_observations
        WHERE settlement=? AND year<? ORDER BY year DESC LIMIT 5''', (site, year)).fetchall()
    n = len(history)
    if n:
        # A weighted local normal dampens one-year extremes while retaining recent change.
        weights = list(range(n, 0, -1))
        denominator = sum(weights)
        predicted_moisture = round(
            sum(row[0] * weight for row, weight in zip(history, weights)) / denominator)
        predicted_temperature = round(
            sum(row[1] * weight for row, weight in zip(history, weights)) / denominator)
        prior = db.execute('''SELECT
            expected_moisture,
            expected_temperature,
            actual_moisture,
            actual_temperature
        FROM sky_forecasts WHERE settlement=? AND resolved IS NOT NULL ORDER BY target_year DESC LIMIT 3''',
                           (site,)).fetchall()
        if prior:
            # Local calibration corrects a persistent warm/cool or wet/dry bias.
            moisture_bias = round(sum(actual - expected for expected,
                                  _, actual, _ in prior) / len(prior))
            temperature_bias = round(sum(actual - expected for _, expected,
                                     _, actual in prior) / len(prior))
            predicted_moisture = max(0, min(100, predicted_moisture + moisture_bias))
            predicted_temperature = max(0, min(100, predicted_temperature + temperature_bias))
        confidence = min(82, 25 + n * 7 + archive // 5 +
                         sum(row[0] for row in observations) // max(1, len(observations) * 8))
    else:
        predicted_moisture, predicted_temperature = moisture, temperature
        confidence = max(10, min(35, archive // 2))
    # Conjunctions are useful for calendars, but carry no assumed weather influence.
    confidence = max(1, min(100, confidence))
    db.execute('''INSERT OR IGNORE INTO sky_forecasts(settlement,issued,target_year,
        expected_moisture,expected_temperature,confidence,basis_years,conjunction)
        VALUES(?,?,?,?,?,?,?,?)''',
               (site, year, year + 1, predicted_moisture, predicted_temperature, confidence, n, conjunction))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    review(world.db, year, int(world.meta('seed')))


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    observatory = db.execute('''SELECT
        founded,
        scholar,
        instrument_quality,
        archive_quality,
        condition
    FROM observatories WHERE settlement=?''', (site,)).fetchone()
    if not observatory:
        print('No observatory is recorded at that settlement.')
        return
    founded, scholar, instrument, archive, condition = observatory
    print(f'Observatory at settlement #{site} | founded {founded} | scholar #{scholar or "none"}')
    print(f'Instruments {instrument}/100 | archive {archive}/100 | condition {condition}/100')
    resolved = db.execute('''SELECT count(*),avg(error),avg(confidence)
        FROM sky_forecasts WHERE settlement=? AND resolved IS NOT NULL''', (site,)).fetchone()
    if resolved[0]:
        print(f'Calibration: {resolved[0]} resolved forecasts | mean combined error '
              f'{resolved[1]:.1f} points | mean confidence {resolved[2]:.1f}%')
    else:
        print('Calibration: no resolved forecasts yet')
    rows = db.execute('''SELECT
        f.issued,
        f.target_year,
        f.expected_moisture,
        f.expected_temperature,
        f.confidence,
        f.basis_years,
        f.resolved,
        f.actual_moisture,
        f.actual_temperature,
        f.error,
        o.conjunction,
        o.meteor_activity,
        o.aurora,
        o.eclipse
    FROM sky_forecasts f LEFT JOIN sky_observations o
            ON o.settlement=f.settlement AND o.year=f.issued
        WHERE f.settlement=? ORDER BY f.target_year DESC LIMIT 15 OFFSET ?''',
                      (site, (page - 1) * 15)).fetchall()
    if not rows:
        print('No forecast records yet.')
    for (issued, target, moist, temp, confidence, basis, resolved, actual_m, actual_t, error,
         conjunction, meteor, aurora, eclipse) in rows:
        outcome = 'pending' if resolved is None else f'actual {actual_m}/{actual_t}, combined error {error}'
        sky = 'unrecorded' if conjunction is None else (
            f'conjunction {conjunction}, meteors {meteor}, aurora {aurora}, eclipse {eclipse}')
        print(f'{issued} to {target}: moisture {moist}, temperature {temp} ({confidence}% confidence, '
              f'{basis} prior years) | {outcome} | sky: {sky}')
