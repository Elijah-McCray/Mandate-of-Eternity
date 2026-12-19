"""Evidence-based local qi, water, soil, and hazard surveys for site planning."""

from mandate_sim.world.civilization import record
from mandate_sim.runtime.registry import page_rows


SCHEMA = """
CREATE TABLE geomantic_surveys(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    surveyor INTEGER REFERENCES people(id),
    qi_flow INTEGER NOT NULL CHECK(qi_flow BETWEEN 0 AND 100),
    water_balance INTEGER NOT NULL CHECK(water_balance BETWEEN 0 AND 100),
    soil_stability INTEGER NOT NULL CHECK(soil_stability BETWEEN 0 AND 100),
    hazard_pressure INTEGER NOT NULL CHECK(hazard_pressure BETWEEN 0 AND 100),
    growth_fit INTEGER NOT NULL CHECK(growth_fit BETWEEN 0 AND 100),
    focus_fit INTEGER NOT NULL CHECK(focus_fit BETWEEN 0 AND 100),
    care_fit INTEGER NOT NULL CHECK(care_fit BETWEEN 0 AND 100),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    method TEXT NOT NULL,
    PRIMARY KEY(settlement,year)
);
CREATE INDEX geomantic_history ON geomantic_surveys(settlement,year DESC);
CREATE TABLE formation_siting(
    formation INTEGER PRIMARY KEY REFERENCES formations(id),
    settlement INTEGER NOT NULL,
    survey_year INTEGER NOT NULL,
    pattern TEXT NOT NULL,
    fit INTEGER NOT NULL CHECK(fit BETWEEN 0 AND 100),
    FOREIGN KEY(settlement,survey_year) REFERENCES geomantic_surveys(settlement,year)
);
"""


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    from mandate_sim.economy import labor_capacity

    db = world.db
    seed = int(world.meta('seed'))
    rows = db.execute('''SELECT s.id,s.qi,s.terrain,c.moisture,c.soil,f.condition,f.pollution,
            coalesce((SELECT max(d.intensity) FROM disasters d WHERE d.settlement=s.id
                AND d.began BETWEEN ?-5 AND ?),0),
            coalesce((SELECT max(h.score) FROM hazard_survey_findings h
                WHERE h.settlement=s.id AND h.year BETWEEN ?-5 AND ?),0),
            (SELECT p.id FROM people p JOIN professions r ON r.person=p.id
                WHERE p.home=s.id AND p.death IS NULL AND r.profession='scribe'
                ORDER BY p.comprehension DESC,r.qualified DESC,p.id LIMIT 1),
            coalesce((SELECT p.comprehension FROM people p JOIN professions r ON r.person=p.id
                WHERE p.home=s.id AND p.death IS NULL AND r.profession='scribe'
                ORDER BY p.comprehension DESC,r.qualified DESC,p.id LIMIT 1),0),
            coalesce((SELECT r.qualified FROM people p JOIN professions r ON r.person=p.id
                WHERE p.home=s.id AND p.death IS NULL AND r.profession='scribe'
                ORDER BY p.comprehension DESC,r.qualified DESC,p.id LIMIT 1),0)
        FROM settlements s JOIN town_climate c ON c.settlement=s.id
        JOIN field_sources f ON f.site=s.id
        WHERE s.population>0 AND (s.id*31+?)%3=0
          AND NOT EXISTS(SELECT 1 FROM geomantic_surveys g
              WHERE g.settlement=s.id AND g.year>?)
        ORDER BY s.id''', (year, year, year, year, seed, year - 2)).fetchall()
    for (site, qi, terrain, moisture, soil, condition, pollution, disaster, hazard,
         surveyor, comprehension, qualification) in rows:
        candidates = db.execute('''SELECT
            p.id,
            p.comprehension,
            r.qualified
        FROM people p
            JOIN professions r ON r.person=p.id WHERE p.home=? AND p.death IS NULL
              AND r.profession='scribe' AND p.comprehension>=42
            ORDER BY p.comprehension DESC,r.qualified DESC,p.id LIMIT 8''', (site,)).fetchall()
        if not candidates:
            continue
        skills = {person: (skill, qualified) for person, skill, qualified in candidates}
        slots = labor_capacity.service_slots(db, year, (row[0] for row in candidates),
                                             'scholarly field service', 6)
        if not slots:
            continue
        surveyor = slots[0]
        comprehension, qualification = skills[surveyor]
        hazard = max(hazard, disaster)
        qi_flow = max(0, min(100, qi + condition // 4 - pollution // 3))
        water = max(0, min(100, 100 - abs(moisture - 58) * 2))
        stability = max(0, min(100, (soil + condition) // 2 - pollution // 4))
        pressure = max(0, min(100, hazard))
        terrain_fit = {'river valley': 8, 'wetland': 4,
                       'grassland': 5, 'forest': 3, 'highland': 0}.get(terrain, 0)
        growth = max(0, min(100, (water + stability + qi_flow) // 3 - pressure // 4 + terrain_fit))
        focus = max(0, min(100, (qi_flow + condition + 100 - pollution) // 3 - pressure // 3))
        care = max(0, min(100, (stability + 100 - pressure + 100 - pollution) // 3))
        confidence = max(15, min(95, comprehension // 2 + qualification * 12 + condition // 5))
        method = 'qi flow, soil stability, water balance, and recent hazard records'
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
        ).fetchone():
            principles = db.execute(
                'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
                (site,),
            ).fetchone()[0]
            if principles:
                confidence = min(98, confidence + min(8, principles * 2))
                method += ', local spiritual principles'
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cosmic_local_effects'"
        ).fetchone():
            tide = db.execute(
                'SELECT intensity,pressure,restoration FROM cosmic_local_effects WHERE site=? AND year<=? ORDER BY year DESC LIMIT 1',
                (site, year),
            ).fetchone()
            if tide:
                method += f', cosmic tide {tide[0]}'
        db.execute('INSERT INTO geomantic_surveys VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                   (site, year, surveyor, qi_flow, water, stability, pressure, growth, focus, care, confidence, method))
        labor_capacity.record_service(
            db, year, surveyor, 'scholarly field service', 'geomantic survey', site)
        record(db, year, 'geomantic_survey', surveyor,
               f'Surveyed settlement #{site}: growth {growth}, focus {focus}, care {care} '
               f'({confidence}% confidence)')


def current(db, site, year, max_age=5):
    """Current.

    Parameters: db, site, year, max_age.
    """
    return db.execute('''SELECT
        year,
        growth_fit,
        focus_fit,
        care_fit,
        confidence
    FROM geomantic_surveys WHERE settlement=? AND year BETWEEN ? AND ?
        ORDER BY year DESC LIMIT 1''', (site, year - max_age, year)).fetchone()


def fit(survey, pattern):
    """Fit.

    Parameters: survey, pattern.
    """
    if not survey:
        return None
    return {'Green Rain Array': survey[1], 'Gathering Qi Array': survey[2],
            'Quiet Breath Array': survey[3]}.get(pattern)


def site_formation(db, formation, site, year, pattern):
    """Site formation.

    Parameters: db, formation, site, year, pattern.
    """
    survey = current(db, site, year)
    score = fit(survey, pattern)
    if survey and score is not None:
        db.execute('INSERT INTO formation_siting VALUES(?,?,?,?,?)',
                   (formation, site, survey[0], pattern, score))
        # A formation-anchor recommendation is advice rather than an automatic
        # construction order.  Once a real formation is sited from its fresh
        # survey, preserve that adoption and its concrete downstream object.
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='geomantic_recommendations'").fetchone():
            recommendation = db.execute('''SELECT id FROM geomantic_recommendations
                WHERE settlement=? AND recommendation_kind='formation_anchor'
                  AND status='recommended' AND survey_year=?
                ORDER BY score DESC,id DESC LIMIT 1''', (site, survey[0])).fetchone()
            if recommendation:
                db.execute("UPDATE geomantic_recommendations SET status='adopted' WHERE id=?", recommendation)
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='geomantic_recommendation_outcomes'").fetchone():
                    db.execute('''INSERT OR IGNORE INTO geomantic_recommendation_outcomes
                        (recommendation,outcome_year,outcome_kind,linked_id,detail) VALUES(?,?,?,?,?)''',
                        (recommendation[0], year, 'formation_sited', formation,
                         f'{pattern} was sited using the recommended local formation anchor'))
    return score, survey[4] if survey else None


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for year, surveyor, qi, water, soil, hazard, growth, focus, care, confidence, method in page_rows(db, '''SELECT
        year,surveyor,qi_flow,water_balance,soil_stability,hazard_pressure,growth_fit,focus_fit,
        care_fit,confidence,method FROM geomantic_surveys WHERE settlement=? ORDER BY year DESC''',
                                                                                                      (site,), page):
        print(f'Year {year} | surveyor #{surveyor} | confidence {confidence}% | '
              f'qi {qi}, water {water}, soil {soil}, hazard {hazard}')
        print(f'  Site fit: growth {growth}, focus {focus}, care {care} | {method}')
    for formation, pattern, survey_year, score in db.execute('''SELECT
        f.formation,
        f.pattern,
        f.survey_year,
        f.fit
    FROM formation_siting f JOIN formations x ON x.id=f.formation
        WHERE x.settlement=? ORDER BY f.survey_year DESC,f.formation DESC LIMIT 15''', (site,)):
        print(f'  Formation #{formation} {pattern} used year {survey_year} survey fit {score}/100')
