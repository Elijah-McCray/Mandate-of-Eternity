"""Dated geomantic recommendations derived only from recorded local surveys."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules

SCHEMA = """
CREATE TABLE geomantic_recommendations(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), survey_year INTEGER NOT NULL,
    recommendation_kind TEXT NOT NULL CHECK(recommendation_kind IN ('formation_anchor','watershed_restoration','habitat_restoration','defer_development')),
    score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100), confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    rationale TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('recommended','adopted','superseded')),
    UNIQUE(settlement,survey_year,recommendation_kind)
);
CREATE INDEX geomantic_recommendations_site ON geomantic_recommendations(settlement,status,survey_year DESC);
CREATE TABLE geomantic_recommendation_outcomes(
    recommendation INTEGER PRIMARY KEY REFERENCES geomantic_recommendations(id),
    outcome_year INTEGER NOT NULL,
    outcome_kind TEXT NOT NULL CHECK(outcome_kind IN ('formation_sited','restoration_opened','superseded')),
    linked_id INTEGER,
    detail TEXT NOT NULL
);
"""


def step_planning(db, year):
    """Translate fresh survey evidence into bounded, inspectable opportunities."""
    surveys = db.execute('''SELECT settlement,year,qi_flow,water_balance,soil_stability,hazard_pressure,
        growth_fit,focus_fit,care_fit,confidence FROM geomantic_surveys WHERE year=? ORDER BY settlement''', (year,)).fetchall()
    for site, survey_year, qi, water, soil, hazard, growth, focus, care, confidence in surveys:
        choices = []
        if confidence >= 45 and focus >= 62 and hazard <= 45:
            choices.append(('formation_anchor', focus, 'stable local flow supports a surveyed formation anchor'))
        if confidence >= 45 and (water < 48 or soil < 48) and care >= 42:
            choices.append(('watershed_restoration', care, 'surveyed water or soil imbalance supports watershed restoration'))
        if confidence >= 45 and growth < 45 and care >= 48:
            choices.append(('habitat_restoration', care, 'low growth fit with viable care conditions supports habitat recovery'))
        if hazard >= 65 or confidence < 35:
            choices.append(('defer_development', max(hazard, 100 - confidence), 'hazard pressure or uncertainty makes expansion unsuitable'))
        for kind, score, rationale in choices:
            db.execute("UPDATE geomantic_recommendations SET status='superseded' WHERE settlement=? AND recommendation_kind=? AND status='recommended'", (site, kind))
            db.execute('''INSERT OR IGNORE INTO geomantic_recommendations
                (settlement,survey_year,recommendation_kind,score,confidence,rationale,status) VALUES(?,?,?,?,?,?, 'recommended')''',
                (site, survey_year, kind, score, confidence, rationale))


def step(world, year):
    if rules.get(world.db, 'geomantic-planning-enabled'):
        step_planning(world.db, year)


def inspect(db, page=1):
    for rid, site, sy, kind, score, confidence, rationale, status in page_rows(
        db, '''SELECT id,settlement,survey_year,recommendation_kind,score,confidence,rationale,status
               FROM geomantic_recommendations ORDER BY survey_year DESC,id DESC''', (), page):
        print(f'Geomantic recommendation #{rid} site #{site} survey {sy} [{status}] | {kind} score {score} confidence {confidence}% | {rationale}')
    for rec, year, kind, linked, detail in page_rows(
        db, '''SELECT recommendation,outcome_year,outcome_kind,linked_id,detail
               FROM geomantic_recommendation_outcomes ORDER BY outcome_year DESC,recommendation DESC''', (), page):
        print(f'  Recommendation #{rec} {kind} in {year} | linked #{linked or "-"} | {detail}')
