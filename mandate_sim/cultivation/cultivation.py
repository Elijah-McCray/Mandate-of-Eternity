"""Personal techniques, spiritual gifts, institutions, and annual NPC plans."""

from collections import defaultdict

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.society import news
from mandate_sim.economy.workshops import adjust as craft_material
from mandate_sim.world.rules import get
from mandate_sim.society.aspirations import current as current_aspiration
from mandate_sim.society import intentions
from mandate_sim.institutions.sect_vaults import READABLE
from mandate_sim.cultivation import knowledge_provenance


SCHEMA = """
CREATE TABLE techniques(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, founder INTEGER REFERENCES people(id),
    parent INTEGER REFERENCES techniques(id), year INTEGER NOT NULL, affinity INTEGER NOT NULL,
    power INTEGER NOT NULL, difficulty INTEGER NOT NULL, lost_year INTEGER
);
CREATE TABLE knowledge(
    person INTEGER REFERENCES people(id), technique INTEGER REFERENCES techniques(id),
    learned INTEGER NOT NULL, mastery INTEGER NOT NULL, source INTEGER REFERENCES people(id),
    manuscript INTEGER REFERENCES manuscripts(id),
    PRIMARY KEY(person,technique)
);
CREATE INDEX technique_holders ON knowledge(technique,mastery);
CREATE TABLE organizations(
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
    home INTEGER REFERENCES settlements(id), founder INTEGER REFERENCES people(id),
    leader INTEGER REFERENCES people(id), founded INTEGER NOT NULL, house TEXT NOT NULL,
    dissolved INTEGER
);
CREATE UNIQUE INDEX active_organizations ON organizations(kind,home,house) WHERE dissolved IS NULL;
CREATE TABLE memberships(
    person INTEGER REFERENCES people(id), organization INTEGER REFERENCES organizations(id),
    kind TEXT NOT NULL, joined INTEGER NOT NULL, PRIMARY KEY(person,kind)
);
CREATE INDEX organization_members ON memberships(organization,person);
CREATE TABLE manuscripts(
    id INTEGER PRIMARY KEY, technique INTEGER REFERENCES techniques(id),
    organization INTEGER REFERENCES organizations(id), author INTEGER REFERENCES people(id),
    written INTEGER NOT NULL, expires INTEGER NOT NULL, UNIQUE(technique,organization)
);
CREATE TABLE plans(
    person INTEGER PRIMARY KEY REFERENCES people(id), goal TEXT NOT NULL, phase TEXT NOT NULL,
    due INTEGER NOT NULL, target INTEGER REFERENCES techniques(id), reason TEXT NOT NULL,
    updated INTEGER NOT NULL
);
CREATE INDEX plans_due ON plans(due,person);
"""

TECHNIQUE_FORMS = ('Breathing Method', 'Circulation Cycle', 'Meridian Pattern', 'Stillness Art')
TECHNIQUE_PREFIXES = ('Silent', 'Radiant', 'Rooted', 'Deep', 'Ascending', 'Clear')


def gifts(db, pid):
    row = db.execute('SELECT root,aptitude,bone,physique FROM people WHERE id=?', (pid,)).fetchone()
    if row is None:
        return None
    root, aptitude, bone, physique = row
    abilities = []
    if bone:
        abilities.append('Dao bone (+3 progress, +2 study mastery)')
    if physique:
        abilities.append('Spirit physique (+2 progress, allows rootless study)')
    if root >= 6:
        abilities.append('Rare spiritual root (+2 progress)')
    if aptitude >= 97:
        abilities.append('Exceptional aptitude (+1 progress)')
    return ', '.join(abilities) or 'No exceptional gifts recorded'


def train(db, year, preset):
    if preset != 'dawn':
        db.execute('''UPDATE people SET progress=progress+1+aptitude/15+3*bone+2*physique+
            2*(root>=6)+(aptitude>=97)+(SELECT qi/30 FROM settlements WHERE id=people.home)
            WHERE death IS NULL AND (root>0 OR physique>0) AND ?-birth>=14 AND realm<4
            AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=people.id
                            AND i.resolved IS NULL)
            AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=people.id)
            AND NOT EXISTS (SELECT 1 FROM practice_reservations r
                WHERE r.person=people.id AND r.released IS NULL)''', (year,))
    elif db.execute('SELECT 1 FROM techniques WHERE lost_year IS NULL LIMIT 1').fetchone() is None:
        return
    # The strongest compatible known technique contributes once. Its form
    # efficiency advances progress; its measured strain reaches the foundation.
    db.execute('''WITH candidates AS MATERIALIZED (
        SELECT k.person,k.technique,k.mastery,t.power,p.root,
            coalesce(f.coherence,0) coherence,coalesce(f.efficiency,0) efficiency,
            coalesce(f.strain,0) strain,
            1+k.mastery/18+t.power/5+(t.affinity=p.root)*2+
                coalesce((f.coherence+f.efficiency)/50,0) gain
        FROM knowledge k JOIN techniques t ON t.id=k.technique
        JOIN people p ON p.id=k.person LEFT JOIN technique_forms f ON f.technique=t.id
        WHERE p.death IS NULL AND p.realm<4 AND ?-p.birth>=14 AND k.mastery>=15
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id
                          AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM practice_reservations r
              WHERE r.person=p.id AND r.released IS NULL)
    ), ranked AS (
        SELECT *,row_number() OVER(PARTITION BY person ORDER BY gain DESC,mastery DESC,technique) rank
        FROM candidates
    )
    INSERT OR IGNORE INTO technique_practice_years
        (person,year,technique,progress_gain,mastery,power,root,coherence,efficiency,form_strain,
         foundation_strain,applied)
    SELECT person,?,technique,gain,mastery,power,root,coherence,efficiency,strain,
        max(0,(strain-35)/12),0 FROM ranked WHERE rank=1''',(year,year))
    db.execute('''UPDATE people SET progress=progress+y.progress_gain+
        CASE WHEN ?='dawn' THEN aptitude/22+3*bone+2*physique ELSE 0 END
        FROM technique_practice_years y WHERE people.id=y.person AND y.year=? AND y.applied=0''',
        (preset,year))
    db.execute('''INSERT OR IGNORE INTO cultivation_foundations(person,quality)
        SELECT p.id,min(93,20+p.aptitude/4+p.comprehension/5)
        FROM people p JOIN technique_practice_years y ON y.person=p.id
        WHERE y.year=? AND y.applied=0 AND y.foundation_strain>0''',(year,))
    db.execute('''UPDATE cultivation_foundations SET strain=min(100,strain+y.foundation_strain)
        FROM technique_practice_years y WHERE cultivation_foundations.person=y.person
          AND y.year=? AND y.applied=0 AND y.foundation_strain>0''',(year,))
    db.execute('UPDATE technique_practice_years SET applied=1 WHERE year=? AND applied=0',(year,))


def compatible(root, physique, affinity):
    return bool(physique or root and affinity in (0, root))


def learn(db, year, pid, technique, source=None, manuscript=None, mastery=15,
          source_type=None, source_id=None, folio=None):
    inserted = db.execute('INSERT OR IGNORE INTO knowledge VALUES(?,?,?,?,?,?)',
                          (pid,technique,year,mastery,source,manuscript)).rowcount
    if inserted:
        knowledge_provenance.record(db,year,pid,technique,source=source,manuscript=manuscript,
                                    source_type=source_type,source_id=source_id,folio=folio)
        origin = f' from person #{source}' if source else ''
        if manuscript is not None:
            origin = f' from manuscript #{manuscript}'
        record(db,year,'technique_learned',pid,f'Learned technique #{technique}{origin}')
    return bool(inserted)


def invent(db, year, person, parent, rng):
    pid, _, _, root, _, _, _, _, _, _ = person
    if parent is None:
        name = f'{rng.choice(TECHNIQUE_PREFIXES)} {rng.choice(TECHNIQUE_FORMS)}'
        affinity = root if rng.randrange(3) else 0
        power, difficulty = rng.randint(3, 14), rng.randint(12, 30)
    else:
        original, affinity, power, difficulty = db.execute('''SELECT name,affinity,power,difficulty
            FROM techniques WHERE id=?''', (parent,)).fetchone()
        # More powerful variants are generally harder to learn.
        delta = rng.choice((-2, 2, 3, 5))
        power = max(1, min(55, power + delta))
        difficulty = max(8, min(68, difficulty + 2 * delta + rng.randint(-3,3)))
        name = f'{original.split(" / ", 1)[0]} / {rng.choice(TECHNIQUE_PREFIXES)} revision'
    tid = db.execute('''INSERT INTO techniques(name,founder,parent,year,affinity,power,difficulty)
                       VALUES(?,?,?,?,?,?,?)''', (name,pid,parent,year,affinity,power,difficulty)).lastrowid
    db.execute('INSERT INTO knowledge VALUES(?,?,?,?,NULL,NULL)', (pid,tid,year,42))
    knowledge_provenance.record(db,year,pid,tid,source_type='self invention',source_id=tid)
    record(db,year,'technique_invented',pid,
           f'Created technique #{tid}: {name}' + (f' from #{parent}' if parent else ''))
    return tid


def participate(db, year, person, rng):
    pid, home, name, root, realm, _, loyalty, _, _, _ = person
    house = name.split()[0]
    for kind, key in (('clan',house),('sect','')):
        if db.execute('SELECT 1 FROM memberships WHERE person=? AND kind=?',
                      (pid,kind)).fetchone():
            continue
        row = db.execute('''SELECT id FROM organizations WHERE kind=? AND home=? AND house=?
                           AND dissolved IS NULL''', (kind,home,key)).fetchone()
        if kind == 'clan':
            eligible = loyalty >= (55 if row else 78)
        else:
            eligible = (realm>=1 or (root and db.execute(
                'SELECT 1 FROM knowledge WHERE person=? AND mastery>=35', (pid,)).fetchone()))
        if not eligible:
            continue
        if row:
            oid = row[0]
        elif rng.randrange(8 if kind == 'clan' else 12) == 0:
            org_name = f'{house} Clan' if kind == 'clan' else 'Spirit Hall'
            oid = db.execute('''INSERT INTO organizations(kind,name,home,founder,leader,founded,house)
                VALUES(?,?,?,?,?,?,?)''', (kind,org_name,home,pid,pid,year,key)).lastrowid
            record(db,year,f'{kind}_founded',pid,f'Founded {org_name} #{oid} in settlement #{home}')
        else:
            continue
        db.execute('INSERT INTO memberships VALUES(?,?,?,?)', (pid,oid,kind,year))
        record(db,year,f'{kind}_joined',pid,f'Joined {kind} #{oid}')


def upkeep(db, year, first_child):
    db.execute('''INSERT INTO memberships(person,organization,kind,joined)
        SELECT c.id,m.organization,'clan',? FROM people c JOIN memberships m ON m.person=c.mother
        JOIN organizations o ON o.id=m.organization
        WHERE c.id>? AND m.kind='clan' AND o.dissolved IS NULL''', (year,first_child))
    db.execute('DELETE FROM plans WHERE person IN (SELECT id FROM people WHERE death=?)', (year,))
    for oid, kind, previous in db.execute('''SELECT o.id,o.kind,o.leader FROM organizations o
            JOIN people p ON p.id=o.leader WHERE o.dissolved IS NULL AND p.death IS NOT NULL
            ORDER BY o.id''').fetchall():
        heir = db.execute('''SELECT p.id FROM memberships m JOIN people p ON p.id=m.person
            LEFT JOIN sect_responsibilities r ON r.organization=m.organization AND r.person=m.person
            WHERE m.organization=? AND p.death IS NULL AND ?-p.birth>=16
            ORDER BY (r.rank='elder') DESC,p.realm DESC,coalesce(r.merit,0) DESC,p.loyalty DESC,
                     m.joined,p.id LIMIT 1''', (oid,year)).fetchone()
        if heir:
            db.execute('UPDATE organizations SET leader=? WHERE id=?', (heir[0],oid))
            record(db,year,'succession',heir[0],f'Led {kind} #{oid} after person #{previous}')
        else:
            remaining = db.execute('''SELECT p.id FROM memberships m JOIN people p ON p.id=m.person
                WHERE m.organization=? AND p.death IS NULL ORDER BY p.birth,p.id LIMIT 1''',
                (oid,)).fetchone()
            if remaining:
                db.execute('UPDATE organizations SET leader=? WHERE id=?', (remaining[0],oid))
                record(db,year,'succession',remaining[0],f'Inherited {kind} #{oid} as a minor')
            else:
                db.execute('UPDATE organizations SET dissolved=? WHERE id=?', (year,oid))
                cause=record(db,year,'organization_dissolved',previous,f'{kind.title()} #{oid} dissolved')
                from mandate_sim.runtime import institution_work

                institution_work.publish(db,oid,year,cause)


def local_sources(db, home, year):
    teachers = db.execute('''SELECT k.technique,k.person,k.mastery,t.affinity,t.difficulty,NULL
        FROM people p JOIN knowledge k ON k.person=p.id JOIN techniques t ON t.id=k.technique
        WHERE p.home=? AND p.death IS NULL AND k.mastery>=30
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
        ORDER BY k.mastery DESC,p.id,k.technique LIMIT 32''', (home,)).fetchall()
    books = db.execute('''SELECT m.technique,m.author,25,t.affinity,t.difficulty,m.id
        FROM manuscripts m JOIN organizations o ON o.id=m.organization
        JOIN techniques t ON t.id=m.technique
        WHERE o.home=? AND m.expires>=? AND o.dissolved IS NULL
        ORDER BY m.id DESC LIMIT 32''', (home,year)).fetchall()
    return teachers + books


def may_read(db, pid, manuscript):
    return manuscript is None or db.execute('''SELECT 1 FROM manuscripts b
        JOIN memberships m ON m.organization=b.organization WHERE b.id=? AND m.person=?''',
        (manuscript,pid)).fetchone() is not None


def teach_locally(db, year, seed, home, sources):
    from mandate_sim.cultivation import local_lessons

    # Each advanced mentor can offer one lesson. Joining a mentor's group
    # gives precedence when several local candidates are available.
    mentors = set()
    for tid, mentor, mastery, affinity, difficulty, manuscript in sources:
        if manuscript is not None or mastery<35 or mentor in mentors:
            continue
        mentors.add(mentor)
        rng = rng_for(seed,'teaching',year,mentor)
        if rng.randrange(3)==0:
            continue
        pupil = db.execute('''SELECT p.id FROM people p
            WHERE p.home=? AND p.death IS NULL AND p.id!=? AND ?-p.birth>=14
              AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
              AND (p.physique>0 OR (p.root>0 AND (?=0 OR p.root=?)))
              AND p.comprehension+?+8*p.bone>=?
              AND NOT EXISTS (SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.technique=?)
              AND NOT EXISTS (SELECT 1 FROM local_technique_lessons l WHERE l.pupil=p.id AND l.closed_tick IS NULL)
              AND NOT EXISTS (SELECT 1 FROM practice_reservations r WHERE r.person=p.id
                  AND r.released IS NULL AND (r.slot='instruction' OR r.owner_type='research'))
            ORDER BY EXISTS (SELECT 1 FROM memberships a JOIN memberships b
                ON a.organization=b.organization WHERE a.person=? AND b.person=p.id) DESC,
                (p.id*65537+?)%1009,p.id LIMIT 1''',
            (home,mentor,year,affinity,affinity,mastery,difficulty,tid,mentor,rng.randrange(1009))).fetchone()
        if pupil:
            local_lessons.schedule(db,year,home,mentor,pupil[0],tid)


def enact(db, year, seed, person, plan, sources):
    pid, home, _, root, realm, ambition, loyalty, comprehension, bone, physique = person
    rng = rng_for(seed,'planning',year,pid)
    goal, target = plan
    if goal == 'practice':
        difficulty = db.execute('SELECT difficulty FROM techniques WHERE id=?', (target,)).fetchone()[0]
        gain = max(2, 9 + comprehension//9 + 2*bone - difficulty//6)
        db.execute('UPDATE knowledge SET mastery=min(100,mastery+?) WHERE person=? AND technique=?',
                   (gain,pid,target))
    elif goal == 'apprentice':
        from mandate_sim.cultivation import local_lessons, manuscript_studies

        for tid, teacher, mastery, affinity, difficulty, manuscript in sources:
            if tid==target and teacher!=pid and compatible(root,physique,affinity):
                if comprehension+mastery+bone*8 >= difficulty and may_read(db,pid,manuscript):
                    if manuscript is not None:
                        if manuscript_studies.schedule(db,year,home,pid,manuscript,tid):
                            break
                        continue
                    if mastery>=35 and local_lessons.schedule(db,year,home,teacher,pid,tid):
                        break
    elif goal == 'preserve':
        row = db.execute('''SELECT o.id FROM memberships m JOIN organizations o ON o.id=m.organization
            WHERE m.person=? AND o.home=? AND o.dissolved IS NULL
            ORDER BY o.kind DESC,o.id LIMIT 1''', (pid,home)).fetchone()
        if row:
            durable=craft_material(db,home,'paper',-1)
            changed = db.execute('''INSERT INTO manuscripts(technique,organization,author,written,expires)
                VALUES(?,?,?,?,?) ON CONFLICT(technique,organization) DO UPDATE SET
                author=excluded.author,written=excluded.written,expires=excluded.expires
                WHERE manuscripts.expires<excluded.written+10''',
                (target,row[0],pid,year,year+(55 if durable else 35))).rowcount
            if changed:
                record(db,year,'manuscript_written',pid,f'Copied technique #{target} for organization #{row[0]}')
            elif durable:
                craft_material(db,home,'paper',1)
    elif goal == 'seek_affiliation':
        participate(db,year,person,rng)


def select_plan(db, year, seed, person, sources, shortage):
    pid, home, _, root, realm, ambition, loyalty, comprehension, bone, physique = person
    rng = rng_for(seed,'goals',year,pid)
    memberships = {kind for (kind,) in db.execute('SELECT kind FROM memberships WHERE person=?', (pid,))}
    charter = db.execute('''SELECT c.doctrine FROM memberships m JOIN sect_charters c
        ON c.organization=m.organization WHERE m.person=? AND m.kind='sect' ''',(pid,)).fetchone()
    priority = charter[0] if charter else None
    known = dict(db.execute('SELECT technique,mastery FROM knowledge WHERE person=?', (pid,)))
    scores = [(34,'livelihood',None,'Maintaining a livelihood')]
    if shortage:
        scores.append((90,'livelihood',None,'Local food shortage'))
    if ('clan' not in memberships and loyalty>=55) or ('sect' not in memberships and realm):
        scores.append((30+loyalty//3,'seek_affiliation',None,'Seeking local family or sect ties'))
    if root or physique:
        for tid, teacher, mastery, affinity, difficulty, manuscript in sources:
            if manuscript is None and mastery<35:
                continue
            if tid not in known and teacher!=pid and compatible(root,physique,affinity):
                if comprehension+mastery+8*bone >= difficulty and may_read(db,pid,manuscript):
                    scores.append((52+ambition//5-difficulty//5,'apprentice',tid,
                                   'Compatible method available locally'))
                    break
        if known:
            best = max(known,key=lambda tid: (known[tid],-tid))
            mastery = known[best]
            if mastery<100:
                scores.append((65+ambition//5-mastery//6,'practice',best,'Improve mastery of known method'))
            if mastery>=42 and memberships and rng.randrange(2 if priority=='archives' else 4)==0:
                scores.append((84 if priority=='archives' else 76,'preserve',best,
                               'Copy a method into an organization archive'))
            if mastery>=62 and len(known)<8 and comprehension>=50 and rng.randrange(4)==0:
                scores.append((70+ambition//5,'research',best,'Develop a variant of a mastered method'))
        elif year>=5 and rng.randrange(9)==0:
            scores.append((54+comprehension//4,'research',None,'Investigate an original cultivation method'))
    desire,drive=current_aspiration(db,pid)
    if desire and drive>=32:
        scores=[(score+(drive//13 if task==desire.preferred_plan else 0),task,tid,reason)
                for score,task,tid,reason in scores]
        scores=[(score+intentions.preference(db,pid,task),task,tid,reason)
                for score,task,tid,reason in scores]
    _, goal, target, reason = max(scores,key=lambda row: row[0]+rng.randrange(-5,6))
    duration = 3 if goal=='research' else 1
    phase = 'prepare' if goal=='research' else 'act'
    db.execute('''INSERT OR REPLACE INTO plans VALUES(?,?,?,?,?,?,?)''',
               (pid,goal,phase,year+duration,target,reason,year))


PERSON_FIELDS = 'p.id,p.home,p.name,p.root,p.realm,p.ambition,p.loyalty,p.comprehension,p.bone,p.physique'


def step(world, year, first_child):
    from mandate_sim.cultivation import technique_trials

    db = world.db
    seed = int(world.meta('seed'))
    budget=get(db,'planning-slots')
    upkeep(db,year,first_child)
    pending = defaultdict(list)
    for *person, goal, phase, target in db.execute(f'''SELECT {PERSON_FIELDS},a.goal,a.phase,a.target
            FROM plans a JOIN people p ON p.id=a.person WHERE a.due<=? AND p.death IS NULL
            ORDER BY p.id''', (year,)):
        pending[person[1]].append((person,goal,phase,target))
    for home, shortage in db.execute('SELECT id,shortage FROM settlements ORDER BY id').fetchall():
        sources = local_sources(db,home,year)
        for person, goal, phase, target in pending[home]:
            pid = person[0]
            if goal=='research':
                if shortage or not technique_trials.parent_ready(db,pid,target):
                    detail='local food shortage' if shortage else 'parent technique unavailable'
                    record(db,year,'plan_abandoned',pid,f'Research interrupted by {detail}')
                else:
                    if technique_trials.schedule(db,year,pid,home,target,prepared=phase=='act'):
                        db.execute('DELETE FROM plans WHERE person=?',(pid,))
                    else:
                        db.execute('UPDATE plans SET due=?,updated=? WHERE person=?',(year+1,year,pid))
                    continue
            elif goal=='livelihood':
                # Leave the planning pool so newly selected residents get a turn.
                db.execute('DELETE FROM plans WHERE person=?', (pid,))
                continue
            else:
                enact(db,year,seed,person,(goal,target),sources)
            select_plan(db,year,seed,person,sources,shortage)
        active = db.execute('''SELECT count(*) FROM people p WHERE p.home=? AND p.death IS NULL
            AND (EXISTS(SELECT 1 FROM plans a WHERE a.person=p.id)
              OR EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id
                  AND w.activity='design technique' AND w.status='active'))''', (home,)).fetchone()[0]
        slots = max(0,budget-active)
        if slots:
            candidates = db.execute(f'''SELECT {PERSON_FIELDS} FROM people p
                WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=16
                AND NOT EXISTS (SELECT 1 FROM plans WHERE person=p.id)
                AND NOT EXISTS (SELECT 1 FROM work_orders w WHERE w.actor=p.id
                    AND w.activity='design technique' AND w.status='active')
                ORDER BY (p.id*104729+?*7919)%1009,p.id LIMIT ?''',
                (home,year,year+seed%1009,slots)).fetchall()
            for person in candidates:
                select_plan(db,year,seed,person,sources,shortage)
        if not shortage:
            teach_locally(db,year,seed,home,sources)
    for (tid,) in db.execute('''SELECT t.id FROM techniques t WHERE t.lost_year IS NULL
            AND NOT EXISTS (SELECT 1 FROM knowledge k JOIN people p ON p.id=k.person
                            WHERE k.technique=t.id AND p.death IS NULL)
            AND NOT EXISTS (SELECT 1 FROM manuscripts m JOIN organizations o ON o.id=m.organization
                            WHERE m.technique=t.id AND m.expires>=? AND o.dissolved IS NULL)
            AND NOT EXISTS (SELECT 1 FROM folios f JOIN libraries a ON a.id=f.library
                            WHERE f.technique=t.id AND f.expires>=? AND f.condition>=15 AND a.closed IS NULL)
            AND NOT EXISTS (SELECT 1 FROM sect_vault_copies v JOIN organizations o ON o.id=v.sect
                            WHERE v.technique=t.id AND v.retired IS NULL AND v.condition>=? AND o.dissolved IS NULL)
            ORDER BY t.id''', (year,year,READABLE)).fetchall():
        db.execute('UPDATE techniques SET lost_year=? WHERE id=?', (year,tid))
        last=db.execute('''SELECT p.id,p.home FROM knowledge k JOIN people p ON p.id=k.person
            WHERE k.technique=? AND p.home IS NOT NULL ORDER BY p.death DESC,k.learned DESC,p.id LIMIT 1''',
            (tid,)).fetchone()
        detail=f'Technique #{tid} has no living holder or accessible manuscript'
        if last:
            detail+=f'; last recorded at settlement #{last[1]} after holder #{last[0]}'
        event=record(db,year,'technique_lost',None,detail)
        if last:
            news.add_notice(db,year,last[1],'lost knowledge',detail,event=event,lifetime=12)


def inspect_person(db, pid):
    print(f'Gifts: {gifts(db,pid)}')
    practice=db.execute('''SELECT y.year,y.technique,t.name,y.mastery,y.progress_gain,y.form_strain,
            y.foundation_strain FROM technique_practice_years y JOIN techniques t ON t.id=y.technique
        WHERE y.person=? ORDER BY y.year DESC LIMIT 8''',(pid,)).fetchall()
    for year,technique,name,mastery,gain,form_strain,foundation_strain in practice:
        print(f'Technique practice in {year}: #{technique} {name} | mastery {mastery} | '
              f'progress +{gain} | form strain {form_strain} | foundation strain +{foundation_strain}')
    for name, role, oid in db.execute('''SELECT o.name,
            CASE WHEN o.leader=m.person THEN 'leader' ELSE 'member' END,o.id
            FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=?''', (pid,)):
        print(f'{name} #{oid} | {role}')
    plan = db.execute('SELECT goal,phase,due,target,reason FROM plans WHERE person=?',(pid,)).fetchone()
    if plan:
        print(f'Plan: {plan[0]} ({plan[1]}), due year {plan[2]} | target {plan[3] or "none"} | {plan[4]}')


def inspect_knowledge(db, pid):
    rows = db.execute('''SELECT t.id,t.name,k.mastery,k.learned,k.source,k.manuscript
            FROM knowledge k JOIN techniques t ON t.id=k.technique
            WHERE k.person=? ORDER BY k.mastery DESC,t.id''', (pid,)).fetchall()
    if not rows:
        print('No recorded techniques.')
    for tid, name, mastery, learned, source, manuscript in rows:
        print(f'#{tid} {name} | mastery {mastery} | learned year {learned}'
              + (f' from person #{source}' if source else '')
              + (f' from manuscript #{manuscript}' if manuscript else ''))


def print_techniques(db, tid=None, page=1):
    for row in db.execute('''SELECT t.id,t.name,t.founder,t.parent,t.year,t.affinity,t.power,t.difficulty,
        t.lost_year,(SELECT count(*) FROM knowledge k JOIN people p ON p.id=k.person
                     WHERE k.technique=t.id AND p.death IS NULL)
        FROM techniques t WHERE (? IS NULL OR t.id=?) ORDER BY t.id DESC LIMIT 30 OFFSET ?''',
        (tid,tid,30*(page-1))):
        print(f'#{row[0]} {row[1]} | year {row[4]} | founder #{row[2]} | parent {row[3] or "none"} '
              f'| affinity {row[5]} | power {row[6]} | difficulty {row[7]} | {row[9]} living holders'
              + (f' | lost year {row[8]}' if row[8] is not None else ''))
    if tid is not None:
        for manuscript, org, author, written, expires in db.execute('''SELECT id,organization,author,
                written,expires FROM manuscripts WHERE technique=? ORDER BY id''', (tid,)):
            print(f'Manuscript #{manuscript} | organization #{org} | author #{author} '
                  f'| written year {written} | expires after {expires}')


def print_organizations(db, oid=None, page=1):
    for row in db.execute('''SELECT o.id,o.kind,o.name,o.home,o.leader,o.founded,o.dissolved,
            (SELECT count(*) FROM memberships m JOIN people p ON p.id=m.person
             WHERE m.organization=o.id AND p.death IS NULL)
        FROM organizations o WHERE (? IS NULL OR o.id=?) ORDER BY o.id DESC LIMIT 30 OFFSET ?''',
        (oid,oid,30*(page-1))):
        print(f'#{row[0]} {row[2]} ({row[1]}) | settlement #{row[3]} | leader #{row[4]} '
              f'| founded {row[5]} | {row[7]} living members'
              + (f' | dissolved {row[6]}' if row[6] is not None else ''))
    if oid is not None:
        for pid, name, joined, death in db.execute('''SELECT p.id,p.name,m.joined,p.death
                FROM memberships m JOIN people p ON p.id=m.person WHERE m.organization=?
                ORDER BY p.death IS NOT NULL,p.id LIMIT 30''', (oid,)):
            print(f'  Person #{pid} {name} | joined {joined}'
                  + (f' | died {death}' if death is not None else ''))
