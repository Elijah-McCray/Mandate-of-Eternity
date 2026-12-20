"""Population structure, mortality summaries, and settlement carrying-capacity trends.

The hereditary records here deliberately describe biology and aptitude, never moral
worth or social class.  They are populated lazily for people already present in an
old save as well as for newly born people.
"""

from dataclasses import dataclass
import hashlib
import random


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
CREATE TABLE person_traits(
    person INTEGER PRIMARY KEY REFERENCES people(id), recorded_year INTEGER NOT NULL,
    genetic_seed INTEGER NOT NULL, vigor INTEGER NOT NULL CHECK(vigor BETWEEN 0 AND 100),
    learning INTEGER NOT NULL CHECK(learning BETWEEN 0 AND 100),
    sociability INTEGER NOT NULL CHECK(sociability BETWEEN 0 AND 100),
    resilience INTEGER NOT NULL CHECK(resilience BETWEEN 0 AND 100),
    latent_aptitude INTEGER NOT NULL CHECK(latent_aptitude BETWEEN 0 AND 100),
    parentage_status TEXT NOT NULL CHECK(parentage_status IN ('recorded','partial','unknown'))
);
CREATE TABLE person_trait_expression(
    person INTEGER PRIMARY KEY REFERENCES people(id), year INTEGER NOT NULL,
    vigor INTEGER NOT NULL CHECK(vigor BETWEEN 0 AND 100),
    learning INTEGER NOT NULL CHECK(learning BETWEEN 0 AND 100),
    sociability INTEGER NOT NULL CHECK(sociability BETWEEN 0 AND 100),
    resilience INTEGER NOT NULL CHECK(resilience BETWEEN 0 AND 100),
    environment_note TEXT NOT NULL
);
CREATE TABLE aptitude_screenings(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    examiner TEXT NOT NULL, estimate INTEGER NOT NULL CHECK(estimate BETWEEN 0 AND 100),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    basis TEXT NOT NULL, UNIQUE(person,year,examiner)
);
CREATE INDEX aptitude_screenings_person ON aptitude_screenings(person,year DESC);
CREATE TABLE bloodline_definitions(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, origin_event INTEGER REFERENCES events(id),
    origin_year INTEGER NOT NULL, inheritance_rule TEXT NOT NULL
        CHECK(inheritance_rule IN ('dominant','recessive','polygenic')),
    threshold INTEGER NOT NULL CHECK(threshold BETWEEN 1 AND 100),
    penetrance INTEGER NOT NULL CHECK(penetrance BETWEEN 0 AND 100),
    note TEXT NOT NULL
);
CREATE TABLE bloodline_alleles(
    person INTEGER NOT NULL REFERENCES people(id), bloodline INTEGER NOT NULL REFERENCES bloodline_definitions(id),
    copies INTEGER NOT NULL CHECK(copies BETWEEN 0 AND 2), inherited_from INTEGER REFERENCES people(id),
    recorded_year INTEGER NOT NULL, expression TEXT NOT NULL CHECK(expression IN ('dormant','expressed','absent')),
    PRIMARY KEY(person,bloodline)
);
CREATE INDEX bloodline_alleles_carriers ON bloodline_alleles(bloodline,expression,person);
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


def _rng(*parts):
    """Stable local randomness, including for saves which predate a world seed."""
    raw = '|'.join(map(str, parts)).encode('utf-8')
    return random.Random(int.from_bytes(hashlib.blake2b(raw, digest_size=8).digest(), 'little'))


def _inherit(values, rng):
    """Blend actual available parents; noise prevents personality-like determinism."""
    known = [row for row in values if row is not None]
    baseline = sum(known) / len(known) if known else 50
    # Regression toward the population middle represents unrecorded wider ancestry.
    return max(0, min(100, round(baseline * .82 + 50 * .18 + rng.gauss(0, 11))))


def heredity(db, year):
    """Persist inherited potential and bounded environment-dependent expression.

    Unknown parent IDs remain unknown: estimates use a population baseline and never
    fabricate ancestors.  Expression is intentionally separate from genotype so a
    difficult home, illness, education or later experience can change it.
    """
    people = db.execute('''SELECT p.id,p.mother,p.father,p.home,p.birth,
        m.vigor,m.learning,m.sociability,m.resilience,m.latent_aptitude,
        f.vigor,f.learning,f.sociability,f.resilience,f.latent_aptitude
        FROM people p
        LEFT JOIN person_traits m ON m.person=p.mother
        LEFT JOIN person_traits f ON f.person=p.father
        WHERE NOT EXISTS(SELECT 1 FROM person_traits t WHERE t.person=p.id)
        ORDER BY p.birth,p.id LIMIT 120''').fetchall()
    for row in people:
        pid, mother, father, home, birth, *parents = row
        rng = _rng('person-traits', pid, birth)
        groups = [parents[i::5] for i in range(5)]
        traits = [_inherit(group, rng) for group in groups]
        status = 'recorded' if mother is not None and father is not None else ('partial' if mother is not None or father is not None else 'unknown')
        seed = rng.randrange(1, 2 ** 31)
        db.execute('''INSERT INTO person_traits VALUES(?,?,?,?,?,?,?,?,?)''',
                   (pid, year, seed, *traits, status))
        # A screening is a fallible observation, not a disclosure of true aptitude.
        estimate = max(0, min(100, traits[4] + rng.randrange(-18, 19)))
        db.execute('''INSERT INTO aptitude_screenings(person,year,examiner,estimate,confidence,basis)
                      VALUES(?,?, 'birth_registry',?,?,?)''',
                   (pid, year, estimate, 35, 'initial household observation'))

    rows = db.execute('''SELECT t.person,t.vigor,t.learning,t.sociability,t.resilience,p.home
        FROM person_traits t JOIN people p ON p.id=t.person WHERE p.death IS NULL
        ORDER BY t.person LIMIT 240''').fetchall()
    for pid, vigor, learning, sociability, resilience, home in rows:
        shortage = db.execute('SELECT shortage FROM settlement_years WHERE settlement=? AND year=?',
                              (home, year)).fetchone()
        pressure = 12 if shortage and shortage[0] > 0 else 0
        school = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='school_enrollment'").fetchone()
        educated = bool(school and db.execute('SELECT 1 FROM school_enrollment WHERE person=? LIMIT 1', (pid,)).fetchone())
        db.execute('''INSERT INTO person_trait_expression VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(person) DO UPDATE SET year=excluded.year,vigor=excluded.vigor,
            learning=excluded.learning,sociability=excluded.sociability,resilience=excluded.resilience,
            environment_note=excluded.environment_note''',
            (pid, year, max(0, vigor-pressure), min(100, learning+(5 if educated else 0)), sociability,
             min(100, resilience+(2 if pressure else 0)), 'resource pressure' if pressure else ('school exposure' if educated else 'ordinary conditions')))


def establish_bloodline(db, year, name, origin_event=None, rule='polygenic', threshold=55,
                        penetrance=65, note='recorded inherited trait'):
    """Register an attributable biological gift without assigning it to a culture.

    Callers may create an origin event first.  The registry intentionally permits
    dormant carriers, allowing actual family lines to dilute or later re-express.
    """
    if rule not in ('dominant', 'recessive', 'polygenic'):
        raise ValueError('Bloodline rule must be dominant, recessive, or polygenic.')
    return db.execute('''INSERT INTO bloodline_definitions(name,origin_event,origin_year,inheritance_rule,
        threshold,penetrance,note) VALUES(?,?,?,?,?,?,?)''',
        (name, origin_event, year, rule, max(1, min(100, threshold)),
         max(0, min(100, penetrance)), note)).lastrowid


def inherit_bloodlines(db, year):
    """Project registered parental alleles to children with auditable parent links."""
    children = db.execute('''SELECT p.id,p.mother,p.father,p.birth FROM people p
        WHERE NOT EXISTS(SELECT 1 FROM bloodline_alleles a WHERE a.person=p.id)
        AND (p.mother IS NOT NULL OR p.father IS NOT NULL) ORDER BY p.birth,p.id LIMIT 80''').fetchall()
    definitions = db.execute('SELECT id,inheritance_rule,threshold,penetrance FROM bloodline_definitions').fetchall()
    for child, mother, father, birth in children:
        rng = _rng('bloodline-inheritance', child, birth)
        for bid, rule, threshold, penetrance in definitions:
            parental = []
            for parent in (mother, father):
                if parent is not None:
                    row = db.execute('SELECT copies FROM bloodline_alleles WHERE person=? AND bloodline=?',
                                     (parent, bid)).fetchone()
                    if row:
                        parental.append((parent, row[0]))
            if not parental:
                continue
            received = [(parent, 1 if rng.randrange(2) < copies else 0) for parent, copies in parental]
            copies = sum(value for _, value in received)
            genetic_score = copies * 50 + rng.randrange(-12, 13)
            qualifies = copies >= (1 if rule == 'dominant' else 2 if rule == 'recessive' else 1) and genetic_score >= threshold
            expressed = qualifies and rng.randrange(100) < penetrance
            source = next((parent for parent, value in received if value), None)
            db.execute('''INSERT OR IGNORE INTO bloodline_alleles(person,bloodline,copies,inherited_from,recorded_year,expression)
                          VALUES(?,?,?,?,?,?)''',
                       (child, bid, copies, source, year, 'expressed' if expressed else ('dormant' if copies else 'absent')))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    if year % 5 == 0:
        census(db, year)
    mortality(db, year)
    heredity(db, year)
    inherit_bloodlines(db, year)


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
