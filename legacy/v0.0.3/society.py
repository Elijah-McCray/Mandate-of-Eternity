"""Deterministic, sparse social decisions for the annual prototype.

All people have a reproducible base personality; only active social state and
relationships are stored separately. No online services or global NPC knowledge.
"""
import hashlib
import json
import random
from bisect import bisect_left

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
'''

def rng_for(seed, *parts):
    raw='|'.join(map(str,(seed,*parts))).encode()
    return random.Random(int.from_bytes(hashlib.blake2b(raw,digest_size=8).digest(),'little'))

def traits(seed,pid,ambition,loyalty):
    r=rng_for(seed,'personality',pid)
    result={k:r.randrange(101) for k in ('honesty','kindness','patience','courage','greed','empathy','cunning','pride','forgiveness','curiosity','discipline','risk_tolerance','family_devotion','honor')}
    result.update(ambition=ambition,loyalty=loyalty)
    return result

def clamp(n): return max(0,min(100,int(n)))

def choose_goal(t,root,realm,age):
    scores={'cultivate': (t['ambition']+t['discipline'])/2 if root and realm<4 else -1,
            'build_relationships':(t['kindness']+t['empathy']+t['loyalty'])/3,
            'seek_knowledge':(t['curiosity']+t['patience'])/2,
            'seek_status':(t['ambition']+t['pride'])/2,
            'preserve_family':(t['family_devotion']+t['loyalty'])/2,
            'live_quietly':(t['patience']+100-t['risk_tolerance'])/2 + (10 if age>65 else 0)}
    return max(scores,key=scores.get)

def evaluate(t, goal, trust, affection, resentment, commitment, opportunity):
    # Scores are the actual factors used by the simulation, not generated prose.
    factors={'trust':trust,'affection':affection,'resentment':resentment,'commitment':bool(commitment),
             'opportunity':opportunity,'ambition':t['ambition'],'loyalty':t['loyalty'],
             'honesty':t['honesty'],'honor':t['honor'],'forgiveness':t['forgiveness'],
             'kindness':t['kindness'],'goal':goal}
    scores={'avoid':25+(100-trust)*.15+resentment*.25,
            'cooperate':trust*.32+affection*.20+t['kindness']*.22+t['loyalty']*.18-resentment*.35+(8 if commitment else 0),
            'make_agreement':trust*.45+t['loyalty']*.20+t['honesty']*.20-resentment*.3+6 if not commitment and trust>=30 else -1000,
            'betray':(opportunity*.35+t['ambition']*.23+resentment*.38-t['loyalty']*.32-t['honesty']*.18-t['honor']*.20-affection*.12+(12 if goal=='seek_status' else 0)) if commitment else -1000,
            'reconcile':resentment*.43+t['forgiveness']*.32+affection*.17-15 if resentment>=20 else -1000}
    return {k:round(v,3) for k,v in scores.items()},factors

def update_edge(db,a,b,edge,y):
    db.execute('''INSERT INTO relationships VALUES(?,?,?,?,?,?,?,?)
        ON CONFLICT(actor,target) DO UPDATE SET trust=excluded.trust,affection=excluded.affection,
        resentment=excluded.resentment,commitment=excluded.commitment,interactions=excluded.interactions,updated=excluded.updated''',
        (a,b,*edge,y))

def edge_for(db,a,b):
    return list(db.execute('SELECT trust,affection,resentment,commitment,interactions FROM relationships WHERE actor=? AND target=?',(a,b)).fetchone() or (40,20,0,0,0))

def step(world,y):
    db=world.db; seed=int(world.meta('seed'))
    # One staggered cohort of adults each year, plus a more frequent cultivator cohort.
    # Stable ID cohorts bound work at large populations. The annual model is deliberately coarse.
    cohort=db.execute('''SELECT id,ambition,loyalty,root,realm,birth,home FROM people
        WHERE death IS NULL AND birth<=? AND (id%20=? OR (realm>0 AND id%5=?)) ORDER BY id''',(y-16,y%20,y%5)).fetchall()
    local_cohorts={}
    for pid,_,_,_,_,_,home in cohort:
        local_cohorts.setdefault(home,[]).append(pid)
    full=world.meta('full_logging')=='1'
    common_training=world.meta('preset')!='dawn'
    totals={a:0 for a in ('make_agreement','cooperate','betray','reconcile','avoid')}
    for pid,amb,loy,root,realm,birth,home in cohort:
        r=rng_for(seed,'social',y,pid); t=traits(seed,pid,amb,loy)
        goal=choose_goal(t,root,realm,y-birth)
        # Prefer an existing acquaintance (including someone outside this cohort).
        known=db.execute('''SELECT r.target FROM relationships r JOIN people p ON p.id=r.target
           WHERE r.actor=? AND p.death IS NULL ORDER BY r.commitment DESC,r.updated DESC,r.target LIMIT 8''',(pid,)).fetchall()
        if known and r.random()<.8: target=r.choice(known)[0]
        else:
            neighbors=local_cohorts[home]
            if len(neighbors)<2:
                if not known: continue
                target=r.choice(known)[0]
            else:
                i=bisect_left(neighbors,pid)
                j=r.randrange(len(neighbors)-1)
                target=neighbors[j+(j>=i)]
        a=edge_for(db,pid,target); b=edge_for(db,target,pid)
        scores,factors=evaluate(t,goal,*a[:4],r.randrange(101))
        # Store random tie/variation contributions so the decision is auditable.
        for key in scores:
            if scores[key]>-1000: scores[key]=round(scores[key]+r.uniform(-6,6),3)
        action=max(scores,key=scores.get)
        # Mutual agreements require the target's consent, not just the actor's desire.
        if action=='make_agreement':
            # The target may have been selected outside this year's cohort.
            row=db.execute('SELECT ambition,loyalty,root,realm,birth FROM people WHERE id=?',(target,)).fetchone()
            tt=traits(seed,target,row[0],row[1]); tg=choose_goal(tt,row[2],row[3],y-row[4])
            consent_scores,_=evaluate(tt,tg,*b[:4],0)
            consent=consent_scores['make_agreement']>=max(consent_scores['avoid'],consent_scores['betray'])
            factors['target_consent']=consent
            factors['target_agreement_score']=consent_scores['make_agreement']
            if not consent:
                scores['make_agreement']=-1000
                action=max(scores,key=scores.get)
        totals[action]+=1
        reputation_delta=0; event=None
        if action=='make_agreement':
            a[3]=b[3]=1; a[0]=clamp(a[0]+8); b[0]=clamp(b[0]+8)
        elif action=='cooperate':
            a[0]=clamp(a[0]+4); b[0]=clamp(b[0]+6); a[1]=clamp(a[1]+3); b[1]=clamp(b[1]+4)
        elif action=='betray':
            a[3]=b[3]=0; b[0]=clamp(b[0]-45); b[2]=clamp(b[2]+55); b[1]=clamp(b[1]-25); reputation_delta=-8
            # Breaking a study promise frees time for personal training, where available.
            if root and realm<4 and (common_training or db.execute(
                    'SELECT 1 FROM knowledge WHERE person=? AND mastery>=15',(pid,)).fetchone()):
                bonus=1+factors['opportunity']//25
                db.execute('UPDATE people SET progress=progress+? WHERE id=?',(bonus,pid))
                factors['personal_training_gain']=bonus
        elif action=='reconcile':
            a[2]=clamp(a[2]-20); b[2]=clamp(b[2]-8); a[0]=clamp(a[0]+8); b[0]=clamp(b[0]+4)
        if action!='avoid':
            a[4]+=1; b[4]+=1; update_edge(db,pid,target,a,y); update_edge(db,target,pid,b,y)
        # Only meaningful social changes are permanently recorded by default.
        if action in ('make_agreement','betray','reconcile'):
            kind={'make_agreement':'agreement','betray':'betrayal','reconcile':'reconciliation'}[action]
            event=db.execute('INSERT INTO events(year,kind,person,detail) VALUES(?,?,?,?)',(y,kind,pid,f'{kind} involving person #{target}')).lastrowid
        if event is not None or full:
            db.execute('INSERT INTO decisions(year,actor,target,goal,action,scores,factors,event) VALUES(?,?,?,?,?,?,?,?)',(y,pid,target,goal,action,json.dumps(scores,sort_keys=True),json.dumps(factors,sort_keys=True),event))
        db.execute('''INSERT INTO npc_state VALUES(?,?,?,1,?) ON CONFLICT(person) DO UPDATE SET
            goal=excluded.goal,reputation=max(0,min(100,npc_state.reputation+?)),decisions=npc_state.decisions+1,last_year=excluded.last_year''',(pid,goal,clamp(50+reputation_delta),y,reputation_delta))
    db.execute('INSERT INTO social_yearly VALUES(?,?,?,?,?,?)',(y,sum(totals.values()),totals['make_agreement'],totals['cooperate'],totals['betray'],totals['reconcile']))
    return totals

def install(db):
    db.executescript(SCHEMA)
    with db: db.execute("INSERT OR IGNORE INTO meta VALUES('full_logging','0')")

def profile(world,pid):
    row=world.db.execute('SELECT ambition,loyalty,root,realm,birth,death FROM people WHERE id=?',(pid,)).fetchone()
    if not row: print('No such person.'); return
    a,l,root,realm,birth,death=row
    for k,v in sorted(traits(int(world.meta('seed')),pid,a,l).items()): print(f'{k:20} {v:3}/100')
    state=world.db.execute('SELECT goal,reputation,decisions,last_year FROM npc_state WHERE person=?',(pid,)).fetchone()
    if state: print(f'Goal: {state[0]} | Reputation: {state[1]} | Decisions: {state[2]} | Last evaluated: {state[3]}')
    else: print('Initial goal:',choose_goal(traits(int(world.meta('seed')),pid,a,l),root,realm,(death if death is not None else world.year)-birth),'(not yet evaluated)')

def relationships(world,pid,limit=30):
    for row in world.db.execute('''SELECT r.target,p.name,r.trust,r.affection,r.resentment,r.commitment,r.interactions,r.updated FROM relationships r JOIN people p ON p.id=r.target WHERE r.actor=? ORDER BY r.commitment DESC,r.updated DESC,r.target LIMIT ?''',(pid,limit)):
        print(f'#{row[0]} {row[1]} | trust {row[2]} | affection {row[3]} | resentment {row[4]} | agreement {bool(row[5])} | interactions {row[6]} | year {row[7]}')

def decisions(world,pid,limit=20):
    for row in world.db.execute('SELECT id,year,actor,target,goal,action,scores,factors,event FROM decisions WHERE actor=? OR target=? ORDER BY year DESC,id DESC LIMIT ?',(pid,pid,limit)):
        print(f'Decision #{row[0]} year {row[1]}: #{row[2]} -> #{row[3]}: {row[5]} (goal {row[4]}; event {row[8]})')
        print('  scores:',row[6]); print('  factors:',row[7])
