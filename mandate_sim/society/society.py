"""Deterministic, sparse social decisions for the annual prototype.

All people have a reproducible base personality; only active social state and
relationships are stored separately. No online services or global NPC knowledge.
"""
import hashlib
import json
import random
from bisect import bisect_left
from mandate_sim.society import bonds, beliefs
from mandate_sim.society.festivals import shared as shared_festival
from mandate_sim.world.rules import get
from mandate_sim.society import decision_broker

SCHEMA = '''
CREATE TABLE IF NOT EXISTS npc_state(
 person INTEGER PRIMARY KEY REFERENCES people(id), goal TEXT NOT NULL,
 reputation INTEGER NOT NULL DEFAULT 50, decisions INTEGER NOT NULL DEFAULT 0,
 last_year INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS relationships(
 actor INTEGER NOT NULL REFERENCES people(id), target INTEGER NOT NULL REFERENCES people(id),
 trust INTEGER NOT NULL, affection INTEGER NOT NULL, resentment INTEGER NOT NULL,
 commitment INTEGER NOT NULL, interactions INTEGER NOT NULL, updated INTEGER NOT NULL,
 PRIMARY KEY(actor,target), CHECK(actor<>target));
CREATE INDEX IF NOT EXISTS relationships_target ON relationships(target);
CREATE TABLE IF NOT EXISTS decisions(
 id INTEGER PRIMARY KEY, year INTEGER NOT NULL, actor INTEGER NOT NULL REFERENCES people(id),
 target INTEGER REFERENCES people(id), goal TEXT NOT NULL, action TEXT NOT NULL,
 scores TEXT NOT NULL, factors TEXT NOT NULL, event INTEGER REFERENCES events(id));
CREATE INDEX IF NOT EXISTS decisions_actor ON decisions(actor,year);
CREATE INDEX IF NOT EXISTS decisions_target ON decisions(target,year);
CREATE TABLE IF NOT EXISTS social_yearly(year INTEGER PRIMARY KEY, decisions INTEGER NOT NULL,
 agreements INTEGER NOT NULL, cooperation INTEGER NOT NULL, betrayals INTEGER NOT NULL,
 reconciliations INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS person_minds(
 person INTEGER PRIMARY KEY REFERENCES people(id), temperament TEXT NOT NULL,
 affect INTEGER NOT NULL DEFAULT 50 CHECK(affect BETWEEN 0 AND 100),
 needs_pressure INTEGER NOT NULL DEFAULT 0 CHECK(needs_pressure BETWEEN 0 AND 100),
 current_goal TEXT NOT NULL, last_update INTEGER NOT NULL, version INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS goal_plans(
 id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id), goal TEXT NOT NULL,
 created_year INTEGER NOT NULL, target_year INTEGER NOT NULL, progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
 status TEXT NOT NULL CHECK(status IN ('active','suspended','completed','failed','abandoned')),
 suspended_year INTEGER, outcome_year INTEGER, reason TEXT NOT NULL DEFAULT 'self-directed');
CREATE INDEX IF NOT EXISTS goal_plans_person_status ON goal_plans(person,status,target_year,id);
CREATE TABLE IF NOT EXISTS goal_plan_history(
 id INTEGER PRIMARY KEY, plan INTEGER NOT NULL REFERENCES goal_plans(id), year INTEGER NOT NULL,
 transition TEXT NOT NULL CHECK(transition IN ('created','advanced','suspended','resumed','completed','failed','abandoned')),
 progress INTEGER NOT NULL CHECK(progress BETWEEN 0 AND 100), detail TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS goal_plan_history_plan ON goal_plan_history(plan,year,id);
CREATE TABLE IF NOT EXISTS personality_development(
 id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
 trigger_kind TEXT NOT NULL, trait TEXT NOT NULL, delta INTEGER NOT NULL CHECK(delta BETWEEN -5 AND 5),
 evidence_event INTEGER REFERENCES events(id), note TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS personality_development_person ON personality_development(person,year DESC,id DESC);
'''


def rng_for(seed, *parts):
    """Rng for.

    Parameters: seed.
    """
    raw = '|'.join(map(str, (seed, *parts))).encode()
    return random.Random(int.from_bytes(hashlib.blake2b(raw, digest_size=8).digest(), 'little'))


def traits(seed, pid, ambition, loyalty):
    """Traits.

    Parameters: seed, pid, ambition, loyalty.
    """
    r = rng_for(seed, 'personality', pid)
    result = {k: r.randrange(101) for k in ('honesty', 'kindness', 'patience', 'courage', 'greed', 'empathy',
                                            'cunning', 'pride', 'forgiveness', 'curiosity', 'discipline', 'risk_tolerance', 'family_devotion', 'honor')}
    result.update(ambition=ambition, loyalty=loyalty)
    return result


def clamp(n): return max(0, min(100, int(n)))


def expressed_traits(db, seed, pid, ambition, loyalty):
    """Return stable temperament with small, evidence-backed acquired adjustment.

    The adjustment changes preferences, never turns a recorded social outcome into
    an intrinsic moral category.  It is capped so experience informs rather than
    overwrites an adult's baseline temperament.
    """
    result = traits(seed, pid, ambition, loyalty)
    for trait, delta in db.execute('''SELECT trait,sum(delta) FROM personality_development
                                      WHERE person=? GROUP BY trait''', (pid,)):
        if trait in result:
            result[trait] = clamp(result[trait] + max(-18, min(18, delta)))
    return result


def develop_personality(db, pid, year, action, event=None):
    """Record slow temperament plasticity after an observable lived choice."""
    changes = {
        'betray': (('forgiveness', -2), ('cunning', 1)),
        'cooperate': (('kindness', 1), ('patience', 1)),
        'reconcile': (('forgiveness', 2),),
        'avoid': (('risk_tolerance', -1),),
    }.get(action, ())
    for trait, delta in changes:
        db.execute('''INSERT INTO personality_development(person,year,trigger_kind,trait,delta,evidence_event,note)
                      VALUES(?,?,?,?,?,?,?)''',
                   (pid, year, action, trait, delta, event, 'bounded adaptation from recorded social choice'))


def choose_goal(t, root, realm, age):
    """Choose goal.

    Parameters: t, root, realm, age.
    """
    scores = {'cultivate': (t['ambition'] + t['discipline']) / 2 if root and realm < 10 else -1,
              'build_relationships': (t['kindness'] + t['empathy'] + t['loyalty']) / 3,
              'seek_knowledge': (t['curiosity'] + t['patience']) / 2,
              'seek_status': (t['ambition'] + t['pride']) / 2,
              'preserve_family': (t['family_devotion'] + t['loyalty']) / 2,
              'live_quietly': (t['patience'] + 100 - t['risk_tolerance']) / 2 + (10 if age > 65 else 0)}
    return max(scores, key=scores.get)


def evaluate(t, goal, trust, affection, resentment, commitment, opportunity):
    # Scores are the actual factors used by the simulation, not generated prose.
    """Evaluate.

    Parameters: t, goal, trust, affection, resentment, commitment, opportunity.
    """
    factors = {'trust': trust, 'affection': affection, 'resentment': resentment, 'commitment': bool(commitment),
               'opportunity': opportunity, 'ambition': t['ambition'], 'loyalty': t['loyalty'],
               'honesty': t['honesty'], 'honor': t['honor'], 'forgiveness': t['forgiveness'],
               'kindness': t['kindness'], 'goal': goal}
    scores = {'avoid': 25 + (100 - trust) * .15 + resentment * .25,
              'cooperate': trust * .32 + affection * .20 + t['kindness'] * .22 + t['loyalty'] * .18 - resentment * .35 + (8 if commitment else 0),
              'make_agreement': trust * .45 + t['loyalty'] * .20 + t['honesty'] * .20 - resentment * .3 + 6 if not commitment and trust >= 30 else -1000,
              'betray': (opportunity * .35 + t['ambition'] * .23 + resentment * .38 - t['loyalty'] * .32 - t['honesty'] * .18 - t['honor'] * .20 - affection * .12 + (12 if goal == 'seek_status' else 0)) if commitment else -1000,
              'reconcile': resentment * .43 + t['forgiveness'] * .32 + affection * .17 - 15 if resentment >= 20 else -1000}
    return {k: round(v, 3) for k, v in scores.items()}, factors


def update_edge(db, a, b, edge, y):
    """Update edge.

    Parameters: db, a, b, edge, y.
    """
    db.execute('''INSERT INTO relationships VALUES(?,?,?,?,?,?,?,?)
        ON CONFLICT(actor,target) DO UPDATE SET trust=excluded.trust,affection=excluded.affection,
        resentment=excluded.resentment,commitment=excluded.commitment,interactions=excluded.interactions,updated=excluded.updated''',
               (a, b, *edge, y))


def edge_for(db, a, b):
    """Edge for.

    Parameters: db, a, b.
    """
    return list(db.execute('SELECT trust,affection,resentment,commitment,interactions FROM relationships WHERE actor=? AND target=?', (a, b)).fetchone() or (40, 20, 0, 0, 0))


def remember(db, observer, other, year, forgiveness):
    """Recall encounters witnessed by the observer using the decision ledger."""
    rows = db.execute('''SELECT
        year,
        action,
        actor,
        event
    FROM (
        SELECT year,action,actor,event,id FROM decisions
        WHERE actor=? AND target=? AND event IS NOT NULL AND year>=?
        UNION ALL
        SELECT year,action,actor,event,id FROM decisions
        WHERE actor=? AND target=? AND event IS NOT NULL AND year>=?
    ) ORDER BY year DESC,id DESC LIMIT 6''',
                      (observer, other, year - 24, other, observer, year - 24)).fetchall()
    warmth = 0
    caution = 0
    for recalled, action, actor, _ in rows:
        age = year - recalled
        if action == 'betray' and actor == other:
            caution += max(0, 18 - age * (1 + forgiveness // 35))
        elif action == 'reconcile':
            warmth += max(0, 8 - age // 2)
        elif action == 'make_agreement':
            warmth += max(0, 5 - age // 3)
    return min(20, warmth), min(36, caution), [event for _, _, _, event in rows]


def consider_memories(db, scores, factors, observer, other, year, personality):
    """Consider memories.

    Parameters: db, scores, factors, observer, other, year, personality.
    """
    warmth, caution, events = remember(db, observer, other, year, personality['forgiveness'])
    if not events:
        return
    factors.update(recalled_events=events, memory_warmth=warmth, memory_caution=caution)
    scores['avoid'] += caution * .40
    scores['cooperate'] += warmth * .55 - caution * .50
    if scores['make_agreement'] > -1000:
        scores['make_agreement'] += warmth * .45 - caution * .60
    if scores['reconcile'] > -1000:
        scores['reconcile'] += warmth * .35 + caution * personality['forgiveness'] / 450


def _temperament(trait):
    """Return a stable, descriptive temperament without treating it as destiny."""
    if trait['curiosity'] >= 70 and trait['risk_tolerance'] >= 55:
        return 'inquisitive'
    if trait['family_devotion'] >= 70 or trait['empathy'] >= 72:
        return 'protective'
    if trait['discipline'] >= 70 and trait['patience'] >= 55:
        return 'methodical'
    if trait['ambition'] >= 72:
        return 'driven'
    return 'even-tempered'


def _mind_and_plan(db, pid, home, year, trait, goal, action):
    """Persist a bounded plan whose progress is interrupted by actual urgent conditions.

    This intentionally stores only one active plan per person: sparse persistent
    state scales while the old decision ledger remains the detailed social memory.
    """
    hardship = db.execute('''SELECT coalesce(max(s.shortage),0) FROM settlements s
                              WHERE s.id=?''', (home,)).fetchone()[0]
    illness = bool(db.execute("SELECT 1 FROM infirmary_cases WHERE person=? AND outcome IN ('admitted','chronic') LIMIT 1", (pid,)).fetchone()) \
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='infirmary_cases'").fetchone() else False
    pressure = min(100, hardship * 8 + (35 if illness else 0))
    affect = max(0, min(100, 58 + trait['patience'] // 4 + trait['kindness'] // 8 - pressure // 2))
    db.execute('''INSERT INTO person_minds(person,temperament,affect,needs_pressure,current_goal,last_update)
                  VALUES(?,?,?,?,?,?) ON CONFLICT(person) DO UPDATE SET
                  temperament=excluded.temperament,affect=excluded.affect,needs_pressure=excluded.needs_pressure,
                  current_goal=excluded.current_goal,last_update=excluded.last_update,version=person_minds.version+1''',
               (pid, _temperament(trait), affect, pressure, goal, year))
    plan = db.execute("SELECT id,goal,progress,status FROM goal_plans WHERE person=? AND status IN ('active','suspended') ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
    urgent = illness or hardship > 0
    if plan is None:
        target = year + 2 + (pid % 5)
        plan_id = db.execute('''INSERT INTO goal_plans(person,goal,created_year,target_year,status,reason)
                                VALUES(?,?,?,?, 'active',?)''', (pid, goal, year, target, f'chosen action {action}')).lastrowid
        db.execute("INSERT INTO goal_plan_history(plan,year,transition,progress,detail) VALUES(?,?, 'created',0,?)", (plan_id, year, f'goal={goal}; action={action}'))
        return
    plan_id, plan_goal, progress, status = plan
    if urgent and status == 'active':
        db.execute("UPDATE goal_plans SET status='suspended',suspended_year=?,reason=? WHERE id=?", (year, 'urgent health or household need', plan_id))
        db.execute("INSERT INTO goal_plan_history(plan,year,transition,progress,detail) VALUES(?,?, 'suspended',?,?)", (plan_id, year, progress, 'urgent need displaced ordinary plan'))
        return
    if not urgent and status == 'suspended':
        db.execute("UPDATE goal_plans SET status='active',suspended_year=NULL,reason='resumed after urgent need' WHERE id=?", (plan_id,))
        db.execute("INSERT INTO goal_plan_history(plan,year,transition,progress,detail) VALUES(?,?, 'resumed',?,?)", (plan_id, year, progress, 'urgent condition cleared'))
        status = 'active'
    if status != 'active':
        return
    gain = 14 + trait['discipline'] // 12 + (5 if plan_goal == goal else 0)
    updated = min(100, progress + gain)
    if updated >= 100:
        db.execute("UPDATE goal_plans SET progress=100,status='completed',outcome_year=?,reason=? WHERE id=?", (year, f'completed through {action}', plan_id))
        transition, detail = 'completed', f'action={action}'
    elif year >= db.execute('SELECT target_year FROM goal_plans WHERE id=?', (plan_id,)).fetchone()[0]:
        db.execute("UPDATE goal_plans SET progress=?,status='failed',outcome_year=?,reason=? WHERE id=?", (updated, year, 'deadline elapsed', plan_id))
        transition, detail = 'failed', 'deadline elapsed before completion'
    else:
        db.execute('UPDATE goal_plans SET progress=? WHERE id=?', (updated, plan_id))
        transition, detail = 'advanced', f'action={action}'
    db.execute('INSERT INTO goal_plan_history(plan,year,transition,progress,detail) VALUES(?,?,?,?,?)', (plan_id, year, transition, updated, detail))


def step(world, y):
    """Step.

    Parameters: world, y.
    """
    from mandate_sim.society.aspirations import current as current_aspiration
    from mandate_sim.society.philosophies import affinities

    db = world.db
    seed = int(world.meta('seed'))
    broker_mode = get(db, 'decision-broker')
    # One staggered cohort of adults each year, plus a more frequent cultivator cohort.
    # Stable ID cohorts bound work at large populations. The annual model is deliberately coarse.
    period = get(db, 'social-cohort-years')
    cultivator_period = max(2, period // 4)
    cohort = db.execute('''SELECT
        id,
        ambition,
        loyalty,
        root,
        realm,
        birth,
        home
    FROM people
        WHERE death IS NULL AND birth<=? AND (id%?=? OR (realm>0 AND id%?=?))
        AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=people.id)
        AND NOT EXISTS (SELECT 1 FROM secluded_studies d WHERE d.person=people.id AND d.ended IS NULL)
        ORDER BY id''', (y - 16, period, y % period, cultivator_period, y % cultivator_period)).fetchall()
    local_cohorts = {}
    for pid, _, _, _, _, _, home in cohort:
        local_cohorts.setdefault(home, []).append(pid)
    full = world.meta('full_logging') == '1'
    common_training = world.meta('preset') != 'dawn'
    totals = {a: 0 for a in ('make_agreement', 'cooperate', 'betray', 'reconcile', 'avoid')}
    for pid, amb, loy, root, realm, birth, home in cohort:
        r = rng_for(seed, 'social', y, pid)
        t = expressed_traits(db, seed, pid, amb, loy)
        goal = choose_goal(t, root, realm, y - birth)
        if amb + loy >= 100:
            aspiration, drive = current_aspiration(db, pid)
            if aspiration and drive >= 65:
                goal = aspiration.social_goal
        # Prefer an existing acquaintance (including someone outside this cohort).
        known = db.execute('''SELECT r.target FROM relationships r JOIN people p ON p.id=r.target
           WHERE r.actor=? AND p.death IS NULL ORDER BY r.commitment DESC,r.updated DESC,r.target LIMIT 8''', (pid,)).fetchall()
        if known and r.random() < .8:
            target = r.choice(known)[0]
        else:
            neighbors = local_cohorts[home]
            if len(neighbors) < 2:
                if not known:
                    continue
                target = r.choice(known)[0]
            else:
                i = bisect_left(neighbors, pid)
                j = r.randrange(len(neighbors) - 1)
                target = neighbors[j + (j >= i)]
        a = edge_for(db, pid, target)
        b = edge_for(db, target, pid)
        scores, factors = evaluate(t, goal, *a[:4], r.randrange(101))
        relation = bonds.lookup(db, pid, target) if a[4] >= 4 else None
        bonds.adjust(scores, factors, relation)
        beliefs.adjust(db, scores, factors, pid, target, y)
        from mandate_sim.society import theory_mind
        theory_mind.adjust(db, scores, factors, pid, target, y)
        if a[4] and shared_festival(db, pid, target, y):
            scores['cooperate'] += 3
            factors['shared_festival'] = True
        if a[4] >= 3:
            preference, bonus = affinities(db, pid, target)
            if preference and scores[preference] > -1000:
                scores[preference] += bonus
                factors['shared_philosophy_bonus'] = bonus
        if a[4]:
            consider_memories(db, scores, factors, pid, target, y, t)
        decision_broker.advise(db, broker_mode, pid, target, y, scores, goal)
        # Store random tie/variation contributions so the decision is auditable.
        for key in scores:
            if scores[key] > -1000:
                scores[key] = round(scores[key] + r.uniform(-6, 6), 3)
        action = max(scores, key=scores.get)
        # Mutual agreements require the target's consent, not just the actor's desire.
        if action == 'make_agreement':
            # The target may have been selected outside this year's cohort.
            row = db.execute(
                'SELECT ambition,loyalty,root,realm,birth FROM people WHERE id=?', (target,)).fetchone()
            tt = expressed_traits(db, seed, target, row[0], row[1])
            tg = choose_goal(tt, row[2], row[3], y - row[4])
            consent_scores, consent_factors = evaluate(tt, tg, *b[:4], 0)
            bonds.adjust(consent_scores, consent_factors, relation)
            beliefs.adjust(db, consent_scores, consent_factors, target, pid, y)
            if b[4]:
                consider_memories(db, consent_scores, consent_factors, target, pid, y, tt)
            if 'recalled_events' in consent_factors:
                factors['target_recalled_events'] = consent_factors['recalled_events']
            consent = consent_scores['make_agreement'] >= max(
                consent_scores['avoid'], consent_scores['betray'])
            beliefs.forecast(db, pid, target, y, a[0], consent, factors)
            factors['target_consent'] = consent
            factors['target_agreement_score'] = consent_scores['make_agreement']
            if not consent:
                scores['make_agreement'] = -1000
                action = max(scores, key=scores.get)
        _mind_and_plan(db, pid, home, y, t, goal, action)
        totals[action] += 1
        reputation_delta = 0
        event = None
        if action == 'make_agreement':
            a[3] = b[3] = 1
            a[0] = clamp(a[0] + 8)
            b[0] = clamp(b[0] + 8)
        elif action == 'cooperate':
            a[0] = clamp(a[0] + 4)
            b[0] = clamp(b[0] + 6)
            a[1] = clamp(a[1] + 3)
            b[1] = clamp(b[1] + 4)
        elif action == 'betray':
            a[3] = b[3] = 0
            b[0] = clamp(b[0] - 45)
            b[2] = clamp(b[2] + 55)
            b[1] = clamp(b[1] - 25)
            reputation_delta = -8
            # Breaking a study promise frees time for personal training, where available.
            if root and realm < 10 and (common_training or db.execute(
                    'SELECT 1 FROM knowledge WHERE person=? AND mastery>=15', (pid,)).fetchone()):
                bonus = 1 + factors['opportunity'] // 25
                db.execute('UPDATE people SET progress=progress+? WHERE id=?', (bonus, pid))
                factors['personal_training_gain'] = bonus
        elif action == 'reconcile':
            a[2] = clamp(a[2] - 20)
            b[2] = clamp(b[2] - 8)
            a[0] = clamp(a[0] + 8)
            b[0] = clamp(b[0] + 4)
        if action != 'avoid':
            a[4] += 1
            b[4] += 1
            update_edge(db, pid, target, a, y)
            update_edge(db, target, pid, b, y)
            if a[4] >= 4:
                bonds.update(db, y, pid, target, relation, a, b, action)
        # Only meaningful social changes are permanently recorded by default.
        if action in ('make_agreement', 'betray', 'reconcile'):
            kind = {'make_agreement': 'agreement', 'betray': 'betrayal',
                    'reconcile': 'reconciliation'}[action]
            event = db.execute('INSERT INTO events(year,kind,person,detail) VALUES(?,?,?,?)',
                               (y, kind, pid, f'{kind} involving person #{target}')).lastrowid
        if event is not None:
            beliefs.direct(db, y, pid, target, event, action)
        if event is not None or full:
            db.execute('INSERT INTO decisions(year,actor,target,goal,action,scores,factors,event) VALUES(?,?,?,?,?,?,?,?)',
                       (y, pid, target, goal, action, json.dumps(scores, sort_keys=True), json.dumps(factors, sort_keys=True), event))
        develop_personality(db, pid, y, action, event)
        db.execute('''INSERT INTO npc_state VALUES(?,?,?,1,?) ON CONFLICT(person) DO UPDATE SET
            goal=excluded.goal,reputation=max(0,min(100,npc_state.reputation+?)),decisions=npc_state.decisions+1,last_year=excluded.last_year''', (pid, goal, clamp(50 + reputation_delta), y, reputation_delta))
    db.execute('INSERT INTO social_yearly VALUES(?,?,?,?,?,?)', (y, sum(totals.values()),
               totals['make_agreement'], totals['cooperate'], totals['betray'], totals['reconcile']))
    return totals


def install(db):
    """Install.

    Parameters: db.
    """
    from mandate_sim.runtime.schema_migrations import execute_script
    execute_script(db, SCHEMA)
    with db:
        db.execute("INSERT OR IGNORE INTO meta VALUES('full_logging','0')")


def profile(world, pid):
    """Profile.

    Parameters: world, pid.
    """
    row = world.db.execute(
        'SELECT ambition,loyalty,root,realm,birth,death FROM people WHERE id=?', (pid,)).fetchone()
    if not row:
        print('No such person.')
        return
    a, l, root, realm, birth, death = row
    for k, v in sorted(expressed_traits(world.db, int(world.meta('seed')), pid, a, l).items()):
        print(f'{k:20} {v:3}/100')
    state = world.db.execute(
        'SELECT goal,reputation,decisions,last_year FROM npc_state WHERE person=?', (pid,)).fetchone()
    if state:
        print(
            f'Goal: {state[0]} | Reputation: {state[1]} | Decisions: {state[2]} | Last evaluated: {state[3]}')
    else:
        print('Initial goal:', choose_goal(traits(int(world.meta('seed')), pid, a, l), root,
              realm, (death if death is not None else world.year) - birth), '(not yet evaluated)')
    mind = world.db.execute('''SELECT temperament,affect,needs_pressure,current_goal,last_update
                               FROM person_minds WHERE person=?''', (pid,)).fetchone()
    if mind:
        print(f'Mind: {mind[0]} | affect {mind[1]}/100 | needs pressure {mind[2]}/100 | '
              f'current goal {mind[3]} | updated {mind[4]}')
    plan = world.db.execute('''SELECT id,goal,progress,status,created_year,target_year,reason
                               FROM goal_plans WHERE person=? ORDER BY id DESC LIMIT 1''', (pid,)).fetchone()
    if plan:
        print(f'Plan #{plan[0]}: {plan[1]} | {plan[2]}% | {plan[3]} | years {plan[4]}-{plan[5]} | {plan[6]}')


def relationships(world, pid, limit=30):
    """Relationships.

    Parameters: world, pid, limit.
    """
    for row in world.db.execute('''SELECT
        r.target,
        p.name,
        r.trust,
        r.affection,
        r.resentment,
        r.commitment,
        r.interactions,
        r.updated
    FROM relationships r JOIN people p ON p.id=r.target WHERE r.actor=? ORDER BY r.commitment DESC,r.updated DESC,r.target LIMIT ?''', (pid, limit)):
        print(f'#{row[0]} {row[1]} | trust {row[2]} | affection {row[3]} | resentment {row[4]} | agreement {bool(row[5])} | interactions {row[6]} | year {row[7]}')


def decisions(world, pid, limit=20):
    """Decisions.

    Parameters: world, pid, limit.
    """
    for row in world.db.execute('SELECT id,year,actor,target,goal,action,scores,factors,event FROM decisions WHERE actor=? OR target=? ORDER BY year DESC,id DESC LIMIT ?', (pid, pid, limit)):
        print(
            f'Decision #{row[0]} year {row[1]}: #{row[2]} -> #{row[3]}: {row[5]} (goal {row[4]}; event {row[8]})')
        print('  scores:', row[6])
        print('  factors:', row[7])


def memories(world, pid, target):
    """Memories.

    Parameters: world, pid, target.
    """
    person = world.db.execute('SELECT ambition,loyalty FROM people WHERE id=?', (pid,)).fetchone()
    if person is None or not world.db.execute('SELECT 1 FROM people WHERE id=?', (target,)).fetchone():
        print('Person not found.')
        return
    personality = traits(int(world.meta('seed')), pid, *person)
    warmth, caution, events = remember(
        world.db, pid, target, world.year, personality['forgiveness'])
    print(f'Person #{pid} remembers person #{target} | warmth {warmth} | caution {caution}')
    for event in events:
        world.event(event)
