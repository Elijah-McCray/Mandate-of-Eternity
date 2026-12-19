"""Cross-system NPC decision engine with explicit scored factors and social values.

Implements Sections 29, 61, and 74 of the Mandate of Eternity specification:
- Scores competing plans (`cultivate`, `work_trade`, `care_household`,
  `seek_treatment`, `attend_council`, `explore_lead`) using normalized live
  state from `cognitive_profiles`, `household_budgets`, `infirmary_cases`,
  `education_records`, and `convergence_leads`.
- Maintains persistent personal value alignments (`social_value_ties`) and
  stores exact winning factor weights in `npc_decision_logs`.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE social_value_ties(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    updated_year INTEGER NOT NULL,
    duty_weight INTEGER NOT NULL DEFAULT 50 CHECK(duty_weight BETWEEN 0 AND 100),
    kinship_weight INTEGER NOT NULL DEFAULT 55 CHECK(kinship_weight BETWEEN 0 AND 100),
    curiosity_weight INTEGER NOT NULL DEFAULT 48 CHECK(curiosity_weight BETWEEN 0 AND 100),
    ambition_weight INTEGER NOT NULL DEFAULT 50 CHECK(ambition_weight BETWEEN 0 AND 100)
);
CREATE TABLE npc_decision_logs(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    chosen_action TEXT NOT NULL CHECK(chosen_action IN ('cultivate','work_trade','care_household','seek_treatment','attend_council','explore_lead')),
    winning_score INTEGER NOT NULL,
    runner_up_action TEXT NOT NULL,
    reason_summary TEXT NOT NULL
);
CREATE INDEX npc_dec_by_person ON npc_decision_logs(person,year DESC,id DESC);
CREATE INDEX npc_dec_by_action ON npc_decision_logs(chosen_action,year DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _score_actions(db, person, site, realm, values):
    duty, kinship, curiosity, ambition = values
    scores = {
        'cultivate': 28 + ambition // 2 + realm * 5,
        'work_trade': 34 + duty // 3,
        'care_household': 24 + kinship // 2,
        'seek_treatment': 5,
        'attend_council': 18 + duty // 2,
        'explore_lead': 10 + curiosity // 2,
    }
    reasons = {
        'cultivate': f'ambition {ambition}%',
        'work_trade': f'duty {duty}%',
        'care_household': f'kinship {kinship}%',
        'seek_treatment': 'baseline caution',
        'attend_council': f'civic duty {duty}%',
        'explore_lead': f'curiosity {curiosity}%',
    }

    if _has_table(db, 'cognitive_profiles'):
        cp = db.execute(
            'SELECT dominant_drive,fatigue,urgency FROM cognitive_profiles WHERE person=?',
            (person,),
        ).fetchone()
        if cp:
            drive, fatigue, urgency = cp
            if drive == 'cultivation':
                scores['cultivate'] += 18
                reasons['cultivate'] += ', drive=cultivation'
            elif drive == 'recovery':
                scores['seek_treatment'] += 24 + fatigue // 2
                reasons['seek_treatment'] = f'drive=recovery (fatigue {fatigue}%)'
            elif drive == 'legacy':
                scores['attend_council'] += 18 + urgency // 4
                reasons['attend_council'] += f', drive=legacy (urg {urgency}%)'
            elif drive == 'stewardship':
                scores['care_household'] += 12

    if _has_table(db, 'household_budgets'):
        hb = db.execute(
            'SELECT solvency,debt FROM household_budgets WHERE head_person=?',
            (person,),
        ).fetchone()
        if hb:
            if hb[0] == 'distressed':
                scores['work_trade'] += 28
                scores['care_household'] += 22
                scores['cultivate'] -= 18
                reasons['work_trade'] += f', distressed debt {hb[1]}'
            elif hb[0] == 'tight':
                scores['work_trade'] += 14

    if _has_table(db, 'failure_cascades'):
        fc = db.execute(
            '''SELECT max(severity),status FROM failure_cascades
               WHERE settlement=? AND year=(SELECT max(year) FROM failure_cascades WHERE settlement=?)''',
            (site, site),
        ).fetchone()
        if fc and fc[0] is not None and fc[1] in ('propagated', 'systemic'):
            sev, st = fc
            scores['care_household'] += sev * 3
            scores['attend_council'] += sev * 2
            scores['explore_lead'] = max(0, scores['explore_lead'] - sev * 3)
            reasons['care_household'] += f', local {st} shock (sev {sev})'

    if _has_table(db, 'infirmary_cases'):
        ic = db.execute(
            '''SELECT max(severity) FROM infirmary_cases
               WHERE person=? AND outcome IN ('admitted','chronic')''',
            (person,),
        ).fetchone()[0]
        if ic:
            scores['seek_treatment'] += 32 + ic * 8
            reasons['seek_treatment'] = f'active infirmary case sev {ic}/5'

    if _has_table(db, 'convergence_leads'):
        cl = db.execute(
            "SELECT max(confidence) FROM convergence_leads WHERE settlement=? AND status='open'",
            (site,),
        ).fetchone()[0]
        if cl and cl >= 50:
            scores['explore_lead'] += cl // 2
            reasons['explore_lead'] += f', open lead conf {cl}%'

    if _has_table(db, 'rumor_deliveries') and _has_table(db, 'rumor_claims'):
        rrows = db.execute(
            '''SELECT c.topic,c.polarity,d.confidence
               FROM rumor_deliveries d
               JOIN rumor_claims c ON c.id=d.claim
               WHERE d.recipient=? AND c.truth_status<>'discredited'
               ORDER BY d.year DESC,d.id DESC LIMIT 4''',
            (person,),
        ).fetchall()
        for topic, polarity, conf in rrows:
            if conf < 40:
                continue
            if topic in ('market_shortage', 'harvest_outlook') and polarity == 'negative':
                scores['work_trade'] += 8
                scores['care_household'] += 6
                reasons['work_trade'] += f', heard {topic}'
            elif topic == 'ruin_sighting':
                scores['explore_lead'] += 10
                reasons['explore_lead'] += f', heard ruin rumor ({conf}%)'

    if _has_table(db, 'commitment_memory_impacts'):
        mrows = db.execute(
            '''SELECT bias_action,weight_delta,outcome FROM commitment_memory_impacts
               WHERE person=? ORDER BY year DESC,id DESC LIMIT 4''',
            (person,),
        ).fetchall()
        for act, delta, outcome in mrows:
            if act in scores:
                scores[act] += delta
                reasons[act] += f', {outcome} commitment ({delta:+d})'

    if _has_table(db, 'social_ties'):
        trow = db.execute(
            'SELECT max(obligation),max(rivalry) FROM social_ties WHERE actor=?',
            (person,),
        ).fetchone()
        if trow:
            max_obl, max_riv = trow
            if max_obl and max_obl >= 20:
                scores['serve_institution'] += min(8, max_obl // 10)
                reasons['serve_institution'] += f', obligation {max_obl}'
            if max_riv and max_riv >= 25:
                scores['seclude'] += min(6, max_riv // 12)
                reasons['seclude'] += f', rivalry {max_riv}'

    if _has_table(db, 'household_obligations'):
        strained = db.execute(
            "SELECT count(*) FROM household_obligations WHERE sponsor=? AND status='strained'",
            (person,),
        ).fetchone()[0]
        if strained:
            scores['care_household'] += min(12, strained * 6)
            scores['work_trade'] += min(8, strained * 4)
            scores['seclude'] = max(0, scores['seclude'] - min(10, strained * 5))
            reasons['care_household'] += f', {strained} strained obligation(s)'

    if _has_table(db, 'migration_records'):
        cmig = db.execute(
            '''SELECT count(*) FROM migration_records
               WHERE person=? AND reason_code='climate_stress' ''',
            (person,),
        ).fetchone()[0]
        if cmig:
            scores['work_trade'] += min(6, cmig * 3)
            scores['care_household'] += min(6, cmig * 3)
            reasons['work_trade'] += f', displaced by climate stress'

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    best_act, best_score = ranked[0]
    runner_act = ranked[1][0]
    return best_act, best_score, runner_act, reasons[best_act]


def step_decisions(db, year, seed):
    """Update social value profiles and record annual scored NPC decisions."""
    people = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL ORDER BY realm DESC,id LIMIT 24'''
    ).fetchall()
    for pid, site, realm in people:
        existing = db.execute(
            '''SELECT duty_weight,kinship_weight,curiosity_weight,ambition_weight
               FROM social_value_ties WHERE person=?''',
            (pid,),
        ).fetchone()
        if existing is None:
            rng = rng_for(seed, 'val-init', pid, year)
            values = (
                35 + rng.randrange(40),
                35 + rng.randrange(40),
                30 + rng.randrange(45),
                35 + rng.randrange(40),
            )
            db.execute(
                '''INSERT INTO social_value_ties
                   (person,updated_year,duty_weight,kinship_weight,curiosity_weight,ambition_weight)
                   VALUES(?,?,?,?,?,?)''',
                (pid, year, *values),
            )
        else:
            values = existing

        best, score, runner, reason = _score_actions(db, pid, site, realm, values)
        db.execute(
            '''INSERT INTO npc_decision_logs
               (person,settlement,year,chosen_action,winning_score,runner_up_action,reason_summary)
               VALUES(?,?,?,?,?,?,?)''',
            (pid, site, year, best, score, runner, reason),
        )


def step(world, year):
    if not rules.get(world.db, 'decision-engine-enabled'):
        return
    step_decisions(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for did, pid, site, yr, act, score, runner, reason in page_rows(
        db,
        '''SELECT id,person,settlement,year,chosen_action,winning_score,
                  runner_up_action,reason_summary
           FROM npc_decision_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Dec #{did} person #{pid} site #{site} yr {yr} [{act}:{score}] '
            f'(alt {runner}) | {reason}'
        )
