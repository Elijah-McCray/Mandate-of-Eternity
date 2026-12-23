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


def _karma_factor(db, person):
    """Factor in karma merit/debt standing and ascension tier (Section 91)."""
    if not _has_table(db, 'karma_accounts'):
        return StageFactor('KARMA_UNASSESSED', 0, 'No karma ledger present.')
    row = db.execute(
        'SELECT net_karma,ascension_tier FROM karma_accounts WHERE person=?',
        (person,),
    ).fetchone()
    if not row:
        return StageFactor('KARMA_UNASSESSED', 0, 'No personal karma account.')
    net_karma, tier = row
    if tier == 'eligible':
        return StageFactor('KARMA_ASCENSION_ALIGNED', 6, f'Eligible tier (net karma {net_karma}).')
    if tier == 'burdened':
        return StageFactor('KARMA_BURDENED', -8, f'Burdened karma ({net_karma}) adds trial pressure.')
    return StageFactor('KARMA_NEUTRAL', 2 if net_karma >= 20 else 0, f'Tier {tier} (net karma {net_karma}).')


def _composite_and_path_factor(db, settlement, realm):
    """Factor in local codified composite arts and verified alternate realm paths (Sections 44/66/87)."""
    bonus = 0
    notes = []
    if _has_table(db, 'composite_arts'):
        row = db.execute(
            "SELECT max(synergy_score) FROM composite_arts WHERE settlement=? AND status IN ('practiced','codified')",
            (settlement,),
        ).fetchone()
        if row and row[0] is not None and row[0] >= 55:
            bonus += 4
            notes.append(f'composite synergy {row[0]}%')
    if _has_table(db, 'discovered_realm_paths'):
        row = db.execute(
            '''SELECT count(*) FROM discovered_realm_paths
               WHERE settlement=? AND status='verified' AND base_realm<=?''',
            (settlement, realm),
        ).fetchone()
        if row and row[0] > 0:
            bonus += min(5, row[0] * 2)
            notes.append(f'{row[0]} verified alt path(s)')
    if not notes:
        return StageFactor('NO_ALT_PATH_BONUS', 0, 'Conventional realm path only.')
    return StageFactor('ALT_PATH_COMPOSITE_SUPPORT', bonus, '; '.join(notes) + '.')


def _dao_synthesis_factor(db, person):
    """Factor in verified personal Dao principle syntheses (Sections 14/46/87)."""
    if not _has_table(db, 'dao_synthesis_works'):
        return StageFactor('NO_DAO_SYNTHESIS', 0, 'No Dao synthesis registry present.')
    row = db.execute(
        '''SELECT max(local_modifier_cap),count(*) FROM dao_synthesis_works
           WHERE author=? AND status='verified' ''',
        (person,),
    ).fetchone()
    if not row or not row[1]:
        return StageFactor('NO_DAO_SYNTHESIS', 0, 'No verified personal Dao synthesis.')
    cap, cnt = row
    bonus = max(2, min(10, (cap or 4) // 2 + min(3, cnt)))
    return StageFactor('DAO_SYNTHESIS_COHERENCE', bonus, f'{cnt} verified Dao synthesis(es), cap +{cap}%.')


def _technique_lineage_factor(db, settlement):
    """Factor in local multi-parent technique fusion DAG archives (Sections 15/47)."""
    if not _has_table(db, 'technique_lineage_nodes'):
        return StageFactor('NO_TECHNIQUE_LINEAGE', 0, 'No technique lineage DAG present.')
    cnt = db.execute(
        "SELECT count(*) FROM technique_lineage_nodes WHERE settlement=? AND node_kind='fusion'",
        (settlement,),
    ).fetchone()[0]
    if not cnt:
        return StageFactor('NO_TECHNIQUE_LINEAGE', 0, 'No local fusion lineage nodes.')
    bonus = min(5, cnt)
    return StageFactor('TECHNIQUE_FUSION_ARCHIVE', bonus, f'{cnt} fused lineage node(s) available locally.')


def _meridian_strain_factor(db, person):
    """Penalize breakthrough readiness when meridians are strained, blocked, or injured."""
    if not _has_table(db, 'meridian_strain_records'):
        return StageFactor('NO_STRAIN_RECORD', 0, 'No meridian strain registry present.')
    row = db.execute(
        'SELECT strain_load,status FROM meridian_strain_records WHERE person=?',
        (person,),
    ).fetchone()
    if not row:
        return StageFactor('MERIDIANS_CLEAR', 0, 'No recorded meridian strain.')
    load, status = row
    if status == 'injured':
        return StageFactor('MERIDIAN_INJURY', -18, f'Meridian strain {load}/100 (injured).')
    if status == 'blocked':
        return StageFactor('MERIDIAN_BLOCKED', -11, f'Meridian strain {load}/100 (blocked).')
    if status == 'strained':
        return StageFactor('MERIDIAN_STRAINED', -5, f'Meridian strain {load}/100 (strained).')
    return StageFactor('MERIDIANS_CLEAR', 2, f'Meridian strain {load}/100 (clear).')


def _bloodline_awakening_factor(db, person):
    """Add bounded affinity bonus for awakened bloodline expressions (Sections 14/41/49)."""
    if not _has_table(db, 'bloodline_expressions'):
        return StageFactor('NO_BLOODLINE_TABLE', 0, 'No bloodline expression registry present.')
    row = db.execute(
        '''SELECT lineage_tag,purity_pct,status FROM bloodline_expressions
           WHERE person=? AND status='awakened' ''',
        (person,),
    ).fetchone()
    if not row:
        return StageFactor('BLOODLINE_DORMANT', 0, 'No awakened bloodline expression.')
    lineage, purity, _ = row
    bonus = max(1, min(7, purity // 15))
    return StageFactor('BLOODLINE_AWAKENED', bonus, f'Awakened {lineage} bloodline ({purity}% purity).')


def _inner_world_factor(db, person):
    """Inspect the canonical inner-world reservoir, or an active legacy aperture."""
    row = db.execute("SELECT stability FROM inner_worlds WHERE person=?", (person,)).fetchone()
    if row is None:
        row = db.execute("SELECT stability FROM inner_world_apertures WHERE owner=? AND status<>'remnant'", (person,)).fetchone()
    if not row:
        return StageFactor('NO_INNER_WORLD', 0, 'No active inner world.')
    stability = row[0]
    if stability < 42:
        return StageFactor('INNER_WORLD_FRACTURED', -10, f'Inner world stability {stability}/100.')
    if stability >= 68:
        return StageFactor('INNER_WORLD_STABLE', 6, f'Inner world stability {stability}/100.')
    return StageFactor('INNER_WORLD_NASCENT', 2, f'Inner world stability {stability}/100.')


def _alchemy_batch_factor(db, settlement, year):
    """Factor in local availability of masterwork/standard alchemy pill batches."""
    if not _has_table(db, 'alchemy_batches'):
        return StageFactor('NO_ALCHEMY_BATCH', 0, 'No alchemy batch ledger present.')
    row = db.execute(
        '''SELECT count(*) FROM alchemy_batches b
           JOIN alchemy_batch_profiles p ON p.batch=b.id
           WHERE b.settlement=? AND b.remaining>0 AND b.made<=? AND b.expires>? AND p.grade='masterwork' ''',
        (settlement, year, year),
    ).fetchone()
    if row and row[0]:
        return StageFactor('MASTERWORK_PILL_ACCESS', min(6, 2 + row[0]), f'{row[0]} masterwork batch(es) stocked locally.')
    return StageFactor('NO_MASTERWORK_PILL', 0, 'No masterwork pill batches stocked locally.')


def _tribulation_scar_factor(db, person):
    """Account for lingering scarring from prior difficult tribulation trials."""
    if not _has_table(db, 'tribulation_records'):
        return StageFactor('NO_TRIBULATION_HISTORY', 0, 'No tribulation ledger present.')
    scars = db.execute(
        "SELECT count(*) FROM tribulation_records WHERE person=? AND outcome='passed_scarred'",
        (person,),
    ).fetchone()[0]
    if scars:
        return StageFactor('TRIBULATION_SCARS', -min(9, scars * 3), f'{scars} prior scarred tribulation(s).')
    return StageFactor('NO_TRIBULATION_SCARS', 0, 'No prior tribulation scarring.')


def _dao_forum_factor(db, settlement):
    """Factor in local consensus insights produced by formal Dao forums."""
    if not _has_table(db, 'dao_forum_sessions'):
        return StageFactor('NO_DAO_FORUMS', 0, 'No Dao forum ledger present.')
    cnt = db.execute(
        "SELECT count(*) FROM dao_forum_sessions WHERE settlement=? AND outcome='consensus'",
        (settlement,),
    ).fetchone()[0]
    if cnt:
        return StageFactor('DAO_FORUM_CONSENSUS', min(5, cnt), f'{cnt} consensus Dao forum(s) held locally.')
    return StageFactor('NO_DAO_CONSENSUS', 0, 'No consensus Dao forum insights locally.')


def _pill_trial_factor(db, settlement, year):
    """Factor in local high-purity breakthroughs achieved by alchemy furnace trials."""
    if not _has_table(db, 'pill_trials'):
        return StageFactor('NO_PILL_TRIALS', 0, 'No pill trial ledger present.')
    cnt = db.execute(
        "SELECT count(*) FROM pill_trials WHERE settlement=? AND year BETWEEN ? AND ? AND outcome='breakthrough'",
        (settlement, year-1, year),
    ).fetchone()[0]
    if cnt:
        return StageFactor('PILL_TRIAL_BREAKTHROUGH', min(4, cnt), f'{cnt} breakthrough alchemy trial(s) recorded locally.')
    return StageFactor('NO_BREAKTHROUGH_TRIALS', 0, 'No breakthrough alchemy trials recorded locally.')


def _scripture_exam_factor(db, settlement, year):
    """Factor in local distinction-level scripture comprehension exam results."""
    if not _has_table(db, 'scripture_exam_logs'):
        return StageFactor('NO_SCRIPTURE_EXAMS', 0, 'No scripture exam ledger present.')
    cnt = db.execute(
        "SELECT count(*) FROM scripture_exam_logs WHERE settlement=? AND year BETWEEN ? AND ? AND outcome='distinction'",
        (settlement, year-1, year),
    ).fetchone()[0]
    if cnt:
        return StageFactor('SCRIPTURE_DISTINCTION', min(4, cnt), f'{cnt} distinction scripture exam(s) recorded locally.')
    return StageFactor('NO_SCRIPTURE_DISTINCTION', 0, 'No distinction scripture exams recorded locally.')


def _tribulation_prep_factor(db, settlement, year):
    """Factor in local tribulation preparation checklists reaching ready state."""
    if not _has_table(db, 'tribulation_prep_logs'):
        return StageFactor('NO_TRIBULATION_PREPS', 0, 'No tribulation prep ledger present.')
    cnt = db.execute(
        "SELECT count(*) FROM tribulation_prep_logs WHERE settlement=? AND year BETWEEN ? AND ? AND status='ready'",
        (settlement, year-1, year),
    ).fetchone()[0]
    if cnt:
        return StageFactor('TRIBULATION_PREP_READY', min(4, cnt), f'{cnt} ready tribulation prep checklist(s) recorded locally.')
    return StageFactor('NO_READY_PREPS', 0, 'No ready tribulation prep checklists recorded locally.')


def _foundation_state_factor(db, person):
    """Use current personal strain and architectural integrity at assessment time."""
    row = db.execute("""SELECT f.quality,f.strain,s.integrity
        FROM cultivation_foundations f LEFT JOIN foundation_structures s ON s.person=f.person
        WHERE f.person=?""", (person,)).fetchone()
    if not row:
        return StageFactor('FOUNDATION_UNASSESSED', 0, 'No personal foundation recorded.')
    quality, strain, integrity = row
    stability = min(100-strain, integrity if integrity is not None else quality)
    code = 'FOUNDATION_FRACTURED' if stability<42 else 'FOUNDATION_INTACT' if stability>=68 else 'FOUNDATION_FLAWED'
    impact = max(-12, min(8, (stability-55)//4))
    return StageFactor(code, impact, f'Personal foundation stability {stability}/100 (strain {strain}).')


def _personal_audit_evidence(db, person, year):
    """Recent personal observations explain state without applying it twice."""
    factors=[]
    for table,subject,field,code in (
        ('karma_audit_logs','cultivator','standing','KARMA_AUDIT_EVIDENCE'),
        ('foundation_audit_logs','cultivator','status','FOUNDATION_AUDIT_EVIDENCE'),
        ('meridian_audit_logs','cultivator','status','MERIDIAN_AUDIT_EVIDENCE'),
        ('inner_world_audits','cultivator','status','INNER_WORLD_AUDIT_EVIDENCE'),
        ('bloodline_audit_logs','carrier','status','BLOODLINE_AUDIT_EVIDENCE'),
    ):
        row=db.execute(f"""SELECT year,{field} FROM {table} WHERE {subject}=?
            AND year BETWEEN ? AND ? ORDER BY year DESC,id DESC LIMIT 1""",
            (person,year-1,year)).fetchone()
        if row:
            factors.append(StageFactor(code,0,f'Personal observation in year {row[0]}: {row[1]}; current state is evaluated separately.'))
    return factors


def _recent_local_audit_factors(db, settlement, year):
    """Apply recent facility hazards only, rather than permanent historical penalties."""
    factors=[]
    for table,condition,code,maximum in (
        ('technique_audit_logs',"status='hazardous'",'TECHNIQUE_HAZARDOUS',5),
        ('alchemy_audit_logs',"status='hazardous'",'ALCHEMY_HAZARDOUS',5),
        ('seclusion_audit_logs',"status='unsafe'",'SECLUSION_UNSAFE',5),
        ('pill_vault_audits',"status='spoiled'",'PILL_VAULT_SPOILED',5),
    ):
        num=db.execute(f"""SELECT count(*) FROM {table} WHERE settlement=?
            AND year BETWEEN ? AND ? AND {condition}""",(settlement,year-1,year)).fetchone()[0]
        if num:
            factors.append(StageFactor(code,-min(maximum,num*2),
                f'{num} relevant observations during years {year-1}–{year}.'))
    return factors


def evaluate_candidate(db, person, settlement, realm, progress, age, lifespan, year=None):
    """Compute a complete, auditable breakthrough readiness assessment."""
    if year is None:
        year=int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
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
        _karma_factor(db, person),
        _composite_and_path_factor(db, settlement, realm),
        _dao_synthesis_factor(db, person),
        _technique_lineage_factor(db, settlement),
        _meridian_strain_factor(db, person),
        _bloodline_awakening_factor(db, person),
        _inner_world_factor(db, person),
        _alchemy_batch_factor(db, settlement, year),
        _tribulation_scar_factor(db, person),
        _dao_forum_factor(db, settlement),
        _pill_trial_factor(db, settlement, year),
        _scripture_exam_factor(db, settlement, year),
        _tribulation_prep_factor(db, settlement, year),
        _foundation_state_factor(db, person),
    ]
    factors.extend(_personal_audit_evidence(db,person,year))
    factors.extend(_recent_local_audit_factors(db,settlement,year))
    life_ratio = (age * 100) // max(1, lifespan)
    if life_ratio >= 80:
        factors.append(StageFactor('LIFESPAN_PRESSURE', -9, f'Age {age}/{lifespan} reduces reserve vitality.'))
    elif life_ratio <= 45:
        factors.append(StageFactor('VITALITY_PRIME', 6, f'Age {age}/{lifespan} offers peak vitality.'))

    net_impact = sum(f.impact for f in factors)
    prep_base = min(95, 25 + min(40, max(0, progress) * 40 // max(100,100*(realm+1))) + net_impact // 2)
    preparation = max(0, min(100, prep_base))

    debt = max(0, min(100, 18 + realm * 3 + max(0, -net_impact) - max(0, net_impact)//4))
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


def _persist_assessment(db, pid, site, year, realm, report):
    """Persist the first assessment for a person-year, preserving historical evidence."""
    cur=db.execute("""INSERT OR IGNORE INTO breakthrough_assessments
        (person,settlement,year,current_realm,target_realm,preparation,
         structural_debt,success_probability,backlash_risk,verdict,vector_digest)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (pid,site,year,realm,realm+1,report.preparation,report.structural_debt,
         report.success_probability,report.backlash_risk,report.verdict,report.digest))
    if cur.rowcount:
        db.executemany("""INSERT INTO breakthrough_stage_factors(assessment,factor_code,impact,detail)
            VALUES(?,?,?,?)""",((cur.lastrowid,f.code,f.impact,f.detail) for f in report.factors))


def assess_for_attempt(db, person, year):
    """Assess any actual trial candidate, regardless of population size or ranking."""
    row=db.execute("""SELECT home,realm,progress,?-birth,lifespan FROM people
        WHERE id=? AND death IS NULL AND home IS NOT NULL""",(year,person)).fetchone()
    if not row:
        return None
    site,realm,progress,age,lifespan=row
    cached=db.execute("""SELECT verdict,structural_debt,backlash_risk
        FROM breakthrough_assessments WHERE person=? AND year=? AND current_realm=?""",
        (person,year,realm)).fetchone()
    if cached:
        return cached
    report=evaluate_candidate(db,person,site,realm,progress,age,lifespan,year)
    _persist_assessment(db,person,site,year,realm,report)
    return report.verdict,report.structural_debt,report.backlash_risk


def step_pipeline(db, year):
    """Assess all living practitioners approaching a conventional bottleneck."""
    candidates=db.execute("""SELECT id,home,realm,progress,?-birth,lifespan FROM people
        WHERE death IS NULL AND home IS NOT NULL AND realm>=1 AND realm<10
        AND progress>=70*(realm+1)
        AND NOT EXISTS(SELECT 1 FROM breakthrough_assessments b WHERE b.person=people.id AND b.year=?)
        ORDER BY id""",(year,year))
    for pid,site,realm,progress,age,lifespan in candidates:
        report=evaluate_candidate(db,pid,site,realm,progress,age,lifespan,year)
        _persist_assessment(db,pid,site,year,realm,report)


def latest_assessment(db, person):
    """Latest historical assessment, for observer use rather than current trial gating."""
    return db.execute("""SELECT verdict,structural_debt,backlash_risk FROM breakthrough_assessments
        WHERE person=? ORDER BY year DESC,id DESC LIMIT 1""",(person,)).fetchone()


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
