"""Multi-factor breakthrough readiness pipeline and structural-debt evaluator.

Implements Sections 013, 045, and 086 of the Mandate of Eternity specification:
- Evaluates living practitioners nearing realm bottlenecks across foundation
  condition, compiled technique stability, body-tempering resilience, active
  infirmary strain, and ambient settlement qi.
- Produces immutable, auditable readiness snapshots with itemized factor rows
  so observers can inspect the exact causes of readiness, deferral, or risk.
- Records SHA-256 vector fingerprints to avoid redundant annual entries.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE breakthrough_assessments(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    current_realm INTEGER NOT NULL CHECK(current_realm>=0),
    target_realm INTEGER NOT NULL CHECK(target_realm>current_realm),
    preparation INTEGER NOT NULL CHECK(preparation BETWEEN 0 AND 100),
    structural_debt INTEGER NOT NULL CHECK(structural_debt BETWEEN 0 AND 100),
    success_probability INTEGER NOT NULL CHECK(success_probability BETWEEN 0 AND 100),
    backlash_risk INTEGER NOT NULL CHECK(backlash_risk BETWEEN 0 AND 100),
    verdict TEXT NOT NULL CHECK(verdict IN ('ready','cautious','deferred','hazardous')),
    vector_digest TEXT NOT NULL,
    UNIQUE(person,year)
);
CREATE TABLE breakthrough_stage_factors(
    id INTEGER PRIMARY KEY,
    assessment INTEGER NOT NULL REFERENCES breakthrough_assessments(id),
    factor_code TEXT NOT NULL,
    impact INTEGER NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX bt_assess_by_person ON breakthrough_assessments(person,year DESC,id DESC);
CREATE INDEX bt_assess_by_verdict ON breakthrough_assessments(verdict,year DESC);
CREATE INDEX bt_factors_by_assess ON breakthrough_stage_factors(assessment,factor_code);
"""


@dataclass(frozen=True)
class StageFactor:
    code: str
    impact: int
    detail: str


@dataclass(frozen=True)
class ReadinessReport:
    preparation: int
    structural_debt: int
    success_probability: int
    backlash_risk: int
    verdict: str
    digest: str
    factors: tuple


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _qi_factor(db, settlement):
    row = db.execute('SELECT qi FROM settlements WHERE id=?', (settlement,)).fetchone()
    qi = row[0] if row else 30
    if qi >= 70:
        return StageFactor('AMBIENT_QI_ABUNDANT', 12, f'Settlement qi {qi} strongly supports gathering.')
    if qi >= 45:
        return StageFactor('AMBIENT_QI_STEADY', 5, f'Settlement qi {qi} provides steady support.')
    return StageFactor('AMBIENT_QI_THIN', -8, f'Settlement qi {qi} slows consolidation.')


def _body_factor(db, person):
    if not _has_table(db, 'body_tempering_regimens'):
        return StageFactor('BODY_UNTEMPERED', 0, 'No recorded body-tempering regimen.')
    row = db.execute(
        'SELECT stage,conditioning,strain,status FROM body_tempering_regimens WHERE person=?',
        (person,),
    ).fetchone()
    if not row:
        return StageFactor('BODY_BASELINE', 0, 'Baseline physical vessel.')
    stage, cond, strain, status = row
    if status == 'completed':
        return StageFactor('BODY_TEMPERED_COMPLETE', 14, f'Completed tempering at stage {stage}.')
    delta = (stage * 2) + (cond // 25) - (strain // 20)
    return StageFactor(
        'BODY_TEMPERING_ACTIVE',
        max(-10, min(12, delta)),
        f'Stage {stage} ({status}), conditioning {cond}%, strain {strain}%.',
    )


def _technique_factor(db, person):
    if not _has_table(db, 'technique_manifests'):
        return StageFactor('TECH_UNCOMPILED', 0, 'No compiled technique manifest found.')
    if _has_table(db, 'technique_practice_years'):
        row = db.execute(
            '''SELECT m.stability_score,m.meridian_load,m.risk_grade
               FROM technique_practice_years p
               JOIN technique_manifests m ON m.technique=p.technique
               WHERE p.person=? ORDER BY p.year DESC,m.compiled_year DESC LIMIT 1''',
            (person,),
        ).fetchone()
    else:
        row = db.execute(
            '''SELECT stability_score,meridian_load,risk_grade
               FROM technique_manifests ORDER BY compiled_year DESC,id DESC LIMIT 1'''
        ).fetchone()
    if not row:
        return StageFactor('TECH_NO_MANIFEST', 0, 'No manifest bound to active practice.')
    stab, load, risk = row
    if risk == 'safe':
        return StageFactor('TECH_MANIFEST_SAFE', 10, f'Safe manifest (stability {stab}%, load {load}%).')
    if risk == 'moderate':
        return StageFactor('TECH_MANIFEST_MODERATE', 3, f'Moderate manifest (stability {stab}%, load {load}%).')
    if risk == 'demanding':
        return StageFactor('TECH_MANIFEST_DEMANDING', -5, f'Demanding manifest raises load ({load}%).')
    return StageFactor('TECH_MANIFEST_HAZARDOUS', -14, f'Hazardous manifest risks backlash (load {load}%).')


def _injury_factor(db, person):
    if not _has_table(db, 'infirmary_cases'):
        return StageFactor('CLINICAL_CLEAR', 0, 'No infirmary records.')
    row = db.execute(
        '''SELECT ailment,severity,outcome FROM infirmary_cases
           WHERE person=? AND outcome IN ('admitted','chronic')
           ORDER BY severity DESC,admitted_year DESC LIMIT 1''',
        (person,),
    ).fetchone()
    if not row:
        return StageFactor('CLINICAL_CLEAR', 2, 'No active or chronic infirmary cases.')
    ailment, sev, outcome = row
    penalty = -(sev * 4 + (6 if outcome == 'chronic' else 2))
    return StageFactor(
        'CLINICAL_IMPAIRMENT',
        penalty,
        f'Unresolved {outcome} {ailment} (severity {sev}/5).',
    )


def _spring_factor(db, settlement):
    if not _has_table(db, 'spirit_springs'):
        return StageFactor('NO_SPIRIT_SPRING', 0, 'No active spirit spring nearby.')
    row = db.execute(
        '''SELECT purity FROM spirit_springs
           WHERE settlement=? AND status='flowing' ORDER BY purity DESC LIMIT 1''',
        (settlement,),
    ).fetchone()
    if not row:
        return StageFactor('NO_SPIRIT_SPRING', 0, 'No flowing spirit spring nearby.')
    purity = row[0]
    bonus = 6 if purity >= 70 else 3
    return StageFactor('SPIRIT_SPRING_SUPPORT', bonus, f'Flowing spring at purity {purity}%.')


def _aptitude_factor(db, person):
    if not _has_table(db, 'aptitude_profiles'):
        return StageFactor('APTITUDE_UNPROFILED', 0, 'No innate aptitude profile recorded.')
    row = db.execute(
        'SELECT stage,expression,constitution FROM aptitude_profiles WHERE person=?',
        (person,),
    ).fetchone()
    if not row:
        return StageFactor('APTITUDE_UNPROFILED', 0, 'No innate aptitude profile recorded.')
    stage, expr, const = row
    if stage == 'expressed':
        return StageFactor('APTITUDE_EXPRESSED', 8, f'Expressed trait ({expr}%, constitution {const}).')
    if stage == 'strained':
        return StageFactor('APTITUDE_STRAINED', -8, f'Strained aptitude trait (constitution {const}).')
    return StageFactor('APTITUDE_DEVELOPING', 2 if expr >= 40 else 0, f'Aptitude stage {stage} ({expr}%).')


def _anatomy_factor(db, person):
    if not _has_table(db, 'anatomy_plans'):
        return StageFactor('ANATOMY_BASELINE', 0, 'No configured spiritual body plan.')
    row = db.execute(
        'SELECT plan_kind,flow_capacity,integrity,status FROM anatomy_plans WHERE person=?',
        (person,),
    ).fetchone()
    if not row:
        return StageFactor('ANATOMY_BASELINE', 0, 'No configured spiritual body plan.')
    plan, cap, integ, status = row
    if status == 'fractured':
        return StageFactor('ANATOMY_FRACTURED', -12, f'Fractured {plan} (integrity {integ}%).')
    if status == 'congested':
        return StageFactor('ANATOMY_CONGESTED', -6, f'Congested {plan} (capacity {cap}%).')
    return StageFactor('ANATOMY_ALIGNED', 6 if cap >= 70 else 2, f'{plan} ({status}, cap {cap}%).')


def _resonance_factor(db, person):
    """Factor in local Qi resonance, dissipation waste, and overload risk (Section 43)."""
    if not _has_table(db, 'energy_resonance_states'):
        return StageFactor('RESONANCE_UNMEASURED', 0, 'No energy resonance record.')
    row = db.execute(
        'SELECT harmony,dissipation_pct,overload_risk,regime FROM energy_resonance_states WHERE person=?',
        (person,),
    ).fetchone()
    if not row:
        return StageFactor('RESONANCE_UNMEASURED', 0, 'No energy resonance record.')
    harmony, diss, overload, regime = row
    if regime == 'resonant':
        return StageFactor('RESONANCE_HARMONIC', 7, f'Resonant regime (harmony {harmony}%, loss {diss}%).')
    if regime == 'overloaded':
        return StageFactor('RESONANCE_OVERLOADED', -11, f'Overloaded resonance (risk {overload}%, loss {diss}%).')
    if regime == 'dissonant':
        return StageFactor('RESONANCE_DISSONANT', -6, f'Dissonant regime (harmony {harmony}%, loss {diss}%).')
    return StageFactor('RESONANCE_BALANCED', 2 if harmony >= 60 else 0, f'Balanced resonance (harmony {harmony}%).')


def _gift_curse_factor(db, person):
    """Factor in active rare gifts and unmitigated curses (Section 49)."""
    if not _has_table(db, 'personal_gifts_curses'):
        return StageFactor('NO_TRAIT_MODIFIER', 0, 'No gift/curse registry present.')
    rows = db.execute(
        '''SELECT polarity,trait_kind,intensity,stability FROM personal_gifts_curses
           WHERE person=? AND status='active' ORDER BY intensity DESC LIMIT 4''',
        (person,),
    ).fetchall()
    if not rows:
        return StageFactor('NO_ACTIVE_GIFTS_CURSES', 0, 'No active innate gifts or curses.')
    net = 0
    notes = []
    for polarity, kind, intensity, stability in rows:
        if polarity == 'gift':
            bonus = max(2, min(7, intensity // 18))
            if stability < 35:
                bonus -= 3
            net += bonus
            notes.append(f'+{kind}({intensity})')
        else:
            penalty = max(3, min(10, intensity // 12))
            net -= penalty
            notes.append(f'-{kind}({intensity})')
    net = max(-14, min(10, net))
    code = 'ACTIVE_CURSE_BURDEN' if net < 0 else 'ACTIVE_GIFT_SUPPORT'
    return StageFactor(code, net, 'Active traits: ' + ', '.join(notes) + '.')


def evaluate_candidate(db, person, settlement, realm, progress, age, lifespan):
    """Compute a complete, auditable breakthrough readiness assessment."""
    factors = [
        _qi_factor(db, settlement),
        _body_factor(db, person),
        _technique_factor(db, person),
        _injury_factor(db, person),
        _spring_factor(db, settlement),
        _aptitude_factor(db, person),
        _anatomy_factor(db, person),
        _resonance_factor(db, person),
        _gift_curse_factor(db, person),
    ]
    life_ratio = (age * 100) // max(1, lifespan)
    if life_ratio >= 80:
        factors.append(StageFactor('LIFESPAN_PRESSURE', -9, f'Age {age}/{lifespan} reduces reserve vitality.'))
    elif life_ratio <= 45:
        factors.append(StageFactor('VITALITY_PRIME', 6, f'Age {age}/{lifespan} offers peak vitality.'))

    net_impact = sum(f.impact for f in factors)
    prep_base = min(95, 25 + max(0, progress) // 2 + max(0, net_impact))
    preparation = max(0, min(100, prep_base))

    debt = max(0, min(100, 18 + realm * 10 + max(0, -net_impact)))
    success = max(0, min(100, 35 + preparation // 2 - debt // 3))
    backlash = max(0, min(100, 12 + debt // 2 + max(0, 50 - preparation) // 3))

    if backlash >= 62 or any(f.code == 'TECH_MANIFEST_HAZARDOUS' for f in factors):
        verdict = 'hazardous'
    elif preparation < 45 or any(f.code == 'CLINICAL_IMPAIRMENT' for f in factors):
        verdict = 'deferred'
    elif success >= 68 and backlash <= 32:
        verdict = 'ready'
    else:
        verdict = 'cautious'

    payload = {
        'person': person,
        'realm': realm,
        'preparation': preparation,
        'debt': debt,
        'success': success,
        'backlash': backlash,
        'verdict': verdict,
        'factors': [(f.code, f.impact) for f in factors],
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]
    return ReadinessReport(
        preparation=preparation,
        structural_debt=debt,
        success_probability=success,
        backlash_risk=backlash,
        verdict=verdict,
        digest=digest,
        factors=tuple(factors),
    )


def step_pipeline(db, year):
    """Assess up to 24 active cultivators annually and persist factor breakdowns."""
    candidates = db.execute(
        '''SELECT id,home,realm,progress,(?-birth) AS age,lifespan FROM people
           WHERE death IS NULL AND realm>=1 AND realm<10
             AND NOT EXISTS (
                 SELECT 1 FROM breakthrough_assessments b
                 WHERE b.person=people.id AND b.year=?
             )
           ORDER BY realm DESC,progress DESC,id LIMIT 24''',
        (year, year),
    ).fetchall()
    for pid, site, realm, progress, age, lifespan in candidates:
        report = evaluate_candidate(db, pid, site, realm, progress, age, lifespan)
        cur = db.execute(
            '''INSERT OR IGNORE INTO breakthrough_assessments
               (person,settlement,year,current_realm,target_realm,preparation,
                structural_debt,success_probability,backlash_risk,verdict,vector_digest)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            (
                pid, site, year, realm, realm + 1,
                report.preparation, report.structural_debt,
                report.success_probability, report.backlash_risk,
                report.verdict, report.digest,
            ),
        )
        aid = cur.lastrowid
        if cur.rowcount:
            for factor in report.factors:
                db.execute(
                    '''INSERT INTO breakthrough_stage_factors(assessment,factor_code,impact,detail)
                       VALUES(?,?,?,?)''',
                    (aid, factor.code, factor.impact, factor.detail),
                )


def latest_assessment(db, person):
    """Return (verdict, structural_debt, backlash_risk) for latest assessment, or None."""
    if not _has_table(db, 'breakthrough_assessments'):
        return None
    return db.execute(
        '''SELECT verdict,structural_debt,backlash_risk FROM breakthrough_assessments
           WHERE person=? ORDER BY year DESC,id DESC LIMIT 1''',
        (person,),
    ).fetchone()


def step(world, year):
    if not rules.get(world.db, 'breakthrough-pipeline-enabled'):
        return
    step_pipeline(world.db, year)


def inspect(db, person=None, page=1):
    if person is not None:
        sql = '''SELECT id,person,year,current_realm,target_realm,preparation,
                        structural_debt,success_probability,backlash_risk,verdict
                 FROM breakthrough_assessments WHERE person=?
                 ORDER BY year DESC,id DESC'''
        args = (person,)
    else:
        sql = '''SELECT id,person,year,current_realm,target_realm,preparation,
                        structural_debt,success_probability,backlash_risk,verdict
                 FROM breakthrough_assessments ORDER BY year DESC,success_probability DESC,id DESC'''
        args = ()
    for aid, pid, yr, r0, r1, prep, debt, succ, back, verdict in page_rows(db, sql, args, page):
        print(
            f'Assess #{aid} person #{pid} R{r0}->R{r1} [{verdict}] yr {yr} '
            f'| prep {prep}% debt {debt}% | succ {succ}% backlash {back}%'
        )
