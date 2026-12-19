"""Population structure, mortality summaries, and settlement carrying-capacity trends."""

from dataclasses import dataclass


SCHEMA = """
CREATE TABLE age_profiles(
    year INTEGER NOT NULL, settlement INTEGER NOT NULL, cohort INTEGER NOT NULL,
    female INTEGER NOT NULL, male INTEGER NOT NULL, cultivators INTEGER NOT NULL,
    PRIMARY KEY(year,settlement,cohort)
);
CREATE INDEX age_profiles_by_town ON age_profiles(settlement,year DESC,cohort);
CREATE TABLE mortality_causes(
    year INTEGER NOT NULL, cause TEXT NOT NULL, count INTEGER NOT NULL CHECK(count>=0),
    PRIMARY KEY(year,cause)
);
"""


@dataclass(frozen=True)
class Band:
    """Band data and behavior."""
    caption: str
    upper: int | None


BANDS = (
    Band('0–7', 7), Band('8–13', 13), Band('14–17', 17), Band('18–29', 29),
    Band('30–44', 44), Band('45–59', 59), Band('60–74', 74), Band('75–99', 99), Band('100+', None),
)


def bands_sql():
    """Bands sql."""
    return 'CASE ' + ''.join(f'WHEN age<={band.upper} THEN {number} '
                             for number, band in enumerate(BANDS) if band.upper is not None) + f'ELSE {len(BANDS)-1} END'


def census(db, year):
    """Census.

    Parameters: db, year.
    """
    db.execute(f'''INSERT INTO age_profiles
        WITH ages AS (
            SELECT p.home,? - p.birth age,p.sex,p.realm FROM people p WHERE p.death IS NULL
        ), counts AS (
            SELECT home,{bands_sql()} cohort,sum(sex=0) female,sum(sex=1) male,sum(realm>0) cultivators
            FROM ages GROUP BY home,cohort
        )
        SELECT ?,home,cohort,female,male,cultivators FROM counts WHERE home IS NOT NULL
        UNION ALL SELECT ?,0,cohort,sum(female),sum(male),sum(cultivators)
        FROM counts GROUP BY cohort''', (year, year, year))


def mortality(db, year):
    """Mortality.

    Parameters: db, year.
    """
    db.execute('''INSERT INTO mortality_causes
        SELECT ?,trim(detail),count(*) FROM events WHERE kind='death' AND year=? GROUP BY trim(detail)''',
               (year, year))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    if year % 5 == 0:
        census(db, year)
    mortality(db, year)


def pyramid(db, home, requested):
    """Pyramid.

    Parameters: db, home, requested.
    """
    actual = db.execute('''SELECT max(year) FROM age_profiles WHERE settlement=? AND year<=?''',
                        (home, requested)).fetchone()[0]
    if actual is None:
        print('No recorded age profile in that interval.')
        return
    observed = {band: (female, male, cultivators) for band, female, male, cultivators in db.execute('''SELECT
        cohort,
        female,
        male,
        cultivators
    FROM age_profiles WHERE settlement=? AND year=? ORDER BY cohort''',
                                                                                                    (home, actual))}
    peak = max(max(female, male) for female, male, _ in observed.values())
    print(f'Age profile in year {actual:,} | ' + (f'settlement #{home}' if home else 'world'))
    print('      Female                       Male   | cultivators')
    for index in reversed(range(len(BANDS))):
        female, male, cultivators = observed.get(index, (0, 0, 0))
        left = '#' * (female * 17 // max(1, peak))
        right = '#' * (male * 17 // max(1, peak))
        print(
            f'{female:>8,} {left:>17} {BANDS[index].caption:^7} {right:<17} {male:<8,} | {cultivators:,}')


def deaths(db, start, end):
    """Deaths.

    Parameters: db, start, end.
    """
    if start > end:
        raise ValueError('The start year must not follow the end year.')
    labels = db.execute('''SELECT cause,sum(count) FROM mortality_causes WHERE year BETWEEN ? AND ?
        GROUP BY cause ORDER BY sum(count) DESC,cause''', (start, end)).fetchall()
    if not labels:
        print('No recorded causes in that interval.')
        return
    total = sum(count for _, count in labels)
    print(f'Mortality in years {start:,} to {end:,} | {total:,} deaths with recorded causes')
    for cause, count in labels:
        print(f'  {cause} | {count:,} | {count*100/total:.1f}%')


def world_trend(db, latest, span):
    """World trend.

    Parameters: db, latest, span.
    """
    rows = db.execute('''SELECT
        year,
        population,
        births,
        deaths,
        cultivators
    FROM yearly
        WHERE year>? AND year<=? ORDER BY year''', (latest - span, latest)).fetchall()
    if not rows:
        print('No census rows in that interval.')
        return
    since = rows[0]
    end = rows[-1]
    births = sum(row[2] for row in rows)
    deaths = sum(row[3] for row in rows)
    share = end[4] * 100 / max(1, end[1])
    print(f'World population | year {since[0]:,} {since[1]:,} to year {end[0]:,} {end[1]:,}')
    print(
        f'  Latest change across displayed endpoints {end[1]-since[1]:+,} | {share:.2f}% cultivators')
    print(f'  In the displayed annual rows | {births:,} births | {deaths:,} deaths')


def town_trend(db, sid, latest, span):
    """Town trend.

    Parameters: db, sid, latest, span.
    """
    town = db.execute('SELECT name,capacity FROM settlements WHERE id=?', (sid,)).fetchone()
    if not town:
        raise ValueError('No such settlement.')
    rows = db.execute('''SELECT
        year,
        population,
        food,
        harvest,
        shortage
    FROM settlement_years
        WHERE settlement=? AND year>? AND year<=? ORDER BY year''', (sid, latest - span, latest)).fetchall()
    if not rows:
        print('No settlement records in that interval.')
        return
    earliest, end = rows[0], rows[-1]
    percapita = end[2] / max(1, end[1])
    capacity = town[1]
    shortage_years = sum(row[4] > 0 for row in rows)
    print(f'{town[0]} | year {earliest[0]} {earliest[1]:,} to year {end[0]} {end[1]:,} '
          f'| population change {end[1]-earliest[1]:+,}')
    print(
        f'  Latest carrying capacity {capacity:,} | latest reserve {percapita:.2f} food units per resident')
    print(
        f'  {shortage_years} shortage years out of {len(rows)} recorded | total shortfall {sum(row[4] for row in rows):,}')
    flows = db.execute('''SELECT count(*) FILTER(WHERE destination=?), count(*) FILTER(WHERE origin=?)
        FROM resident_moves WHERE year>? AND year<=? AND (origin=? OR destination=?)''',
                       (sid, sid, latest - span, latest, sid, sid)).fetchone()
    print(f'  Recorded moves | {flows[0]:,} arrivals | {flows[1]:,} departures')


def command(world, args):
    """Command.

    Parameters: world, args.
    """
    if not args:
        world_trend(world.db, world.year, 20)
        return
    mode = args[0]
    if mode == 'pyramid':
        sid = int(args[1]) if len(args) > 1 else 0
        until = int(args[2]) if len(args) > 2 else world.year
        if len(args) > 3:
            raise ValueError('Use demographics pyramid [SETTLEMENT_ID] [YEAR].')
        pyramid(world.db, sid, until)
    elif mode == 'deaths':
        since = int(args[1]) if len(args) > 1 else max(0, world.year - 20)
        until = int(args[2]) if len(args) > 2 else world.year
        if len(args) > 3:
            raise ValueError('Use demographics deaths [FROM_YEAR] [TO_YEAR].')
        deaths(world.db, since, until)
    elif mode in ('town', 'world'):
        has_town = mode == 'town'
        if len(args) > (3 if has_town else 2):
            raise ValueError('Use demographics world [YEARS] or demographics town ID [YEARS].')
        offset = 2 if has_town else 1
        span = int(args[offset]) if len(args) > offset else 20
        if not 1 <= span <= 100000:
            raise ValueError('Use a reporting window of 1 to 100000 years.')
        if has_town:
            town_trend(world.db, int(args[1]), world.year, span)
        else:
            world_trend(world.db, world.year, span)
    else:
        raise ValueError('Use demographics world, town, pyramid or deaths.')
