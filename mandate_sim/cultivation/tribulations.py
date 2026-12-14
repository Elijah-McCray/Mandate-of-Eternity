"""Foundation quality, preparation, and traceable high-realm breakthroughs."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation import foundations, inner_life, imprints
from mandate_sim.world.rules import get
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE cultivation_foundations(
    person INTEGER PRIMARY KEY REFERENCES people(id), quality INTEGER NOT NULL CHECK(quality BETWEEN 0 AND 100),
    strain INTEGER NOT NULL DEFAULT 0 CHECK(strain BETWEEN 0 AND 100),
    prepared INTEGER, retry_after INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE breakthrough_attempts(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    target INTEGER NOT NULL, chance INTEGER NOT NULL CHECK(chance BETWEEN 0 AND 100),
    roll INTEGER NOT NULL CHECK(roll BETWEEN 0 AND 99), outcome TEXT NOT NULL CHECK(outcome IN ('advanced','setback')),
    foundation INTEGER NOT NULL, strain INTEGER NOT NULL, qi INTEGER NOT NULL,
    mastery INTEGER NOT NULL, assistance INTEGER NOT NULL, UNIQUE(person,year)
);
CREATE INDEX breakthrough_attempts_by_person ON breakthrough_attempts(person,year);
CREATE INDEX high_realm_candidates ON people(realm,progress,id) WHERE death IS NULL AND realm BETWEEN 2 AND 3;
"""


def basic(db, year, lifespan):
    db.execute('CREATE TEMP TABLE IF NOT EXISTS ready_for_second(person INTEGER PRIMARY KEY)')
    db.execute('DELETE FROM ready_for_second')
    for person,progress in db.execute(
            'SELECT id,progress FROM people WHERE death IS NULL AND realm=1 AND progress>=200 ORDER BY id'
    ).fetchall():
        gate=foundations.gate(db,person,1)
        if not gate.reason and progress>=gate.progress:
            db.execute('INSERT INTO ready_for_second VALUES(?)',(person,))
    threshold='death IS NULL AND ((realm=0 AND progress>=100) OR (realm=1 AND id IN (SELECT person FROM ready_for_second)))'
    advanced=db.execute(f'''INSERT INTO events(year,kind,person,detail)
        SELECT ?,'breakthrough',id,'realm '||(realm+1) FROM people WHERE {threshold}''',(year,)).rowcount
    db.execute(f'UPDATE people SET realm=realm+1,progress=0,lifespan=lifespan+?*(realm+1) WHERE {threshold}',
               (lifespan,))
    return advanced


def candidates(db, year):
    return db.execute('''SELECT p.id,p.realm,p.aptitude,p.comprehension,p.bone,p.physique,s.qi,s.shortage,
        f.quality,f.strain,f.prepared,f.retry_after,
        coalesce((SELECT max(k.mastery) FROM knowledge k WHERE k.person=p.id),0),
        coalesce((SELECT max(a.quality) FROM artifacts a
              WHERE a.owner=p.id AND a.lost IS NULL AND a.durability>0),0),
        EXISTS (SELECT 1 FROM tonic_consumption g WHERE g.person=p.id AND g.year>=?-2)
        ,coalesce((SELECT max(i.understanding) FROM dao_insights i WHERE i.person=p.id),0),
        coalesce((SELECT max(q.depth*3-q.injury/7) FROM qi_channels q WHERE q.person=p.id),0)
        FROM people p JOIN settlements s ON s.id=p.home LEFT JOIN cultivation_foundations f ON f.person=p.id
        WHERE p.death IS NULL AND p.realm BETWEEN 2 AND 3 AND p.progress>=100*(p.realm+1)
          AND ?-p.birth>=18 AND (f.retry_after IS NULL OR f.retry_after<=?)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
        ORDER BY p.id''',(year,year,year)).fetchall()


def recover(db, year):
    db.execute('''UPDATE cultivation_foundations SET strain=max(0,strain-
        CASE WHEN EXISTS (SELECT 1 FROM path_practitioners q
            WHERE q.person=cultivation_foundations.person AND q.stage>=2) THEN 8 ELSE 5 END)
        WHERE strain>0 AND retry_after<=?''',(year,))


def prepare(db, year, pid, initial, realm):
    db.execute('''INSERT INTO cultivation_foundations(person,quality,prepared) VALUES(?,?,?)
        ON CONFLICT(person) DO UPDATE SET prepared=excluded.prepared''',(pid,initial,year))
    record(db,year,'tribulation_prepared',pid,f'Prepared to attempt realm {realm+1}')


def attempt(db, year, seed, lifespan, candidate):
    pid,realm,aptitude,comprehension,bone,physique,qi,shortage,quality,strain,prepared,_,mastery,artifact,tonic,dao,channels=candidate
    initial=max(12,min(93,20+aptitude//4+comprehension//5+5*bone+3*physique))
    gate=foundations.gate(db,pid,realm)
    progress=db.execute('SELECT progress FROM people WHERE id=?',(pid,)).fetchone()[0]
    if gate.reason or progress<gate.progress:
        return False
    if prepared is None:
        if not shortage:
            prepare(db,year,pid,initial if quality is None else quality,realm)
        return False
    if year-prepared<gate.preparation or shortage:
        return False
    strength=initial if quality is None else quality
    pressure=strain or 0
    assistance=artifact//3+int(tonic)*8+dao//10+channels
    inner=inner_life.pressure(db,pid)
    chance=max(8,min(93,45+strength//3+qi//6+mastery//8+assistance-pressure//3
                    -20*(realm-2)-gate.load-gate.instability-inner))
    roll=rng_for(seed,'tribulation',pid,realm,year).randrange(100)
    success=roll<chance
    db.execute('''INSERT INTO breakthrough_attempts(person,year,target,chance,roll,outcome,
        foundation,strain,qi,mastery,assistance) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
        (pid,year,realm+1,chance,roll,'advanced' if success else 'setback',strength,pressure,qi,mastery,assistance))
    db.execute("""INSERT INTO trial_costs
        SELECT a.id,f.design,?,?,?,?,? FROM breakthrough_attempts a
        JOIN foundation_structures f ON f.person=a.person WHERE a.person=? AND a.year=?""",
        (gate.progress,gate.load,gate.preparation,gate.instability,inner,pid,year))
    if success:
        db.execute('UPDATE people SET realm=?,progress=0,lifespan=lifespan+? WHERE id=?',
                   (realm+1,lifespan*(realm+1),pid))
        db.execute('''UPDATE cultivation_foundations SET quality=min(100,quality+9),strain=0,
            prepared=NULL,retry_after=0 WHERE person=?''',(pid,))
        record(db,year,'breakthrough',pid,f'Realm {realm+1}; passed tribulation ({roll} < {chance})')
    else:
        setback=min(55,(roll-chance)//3+15)
        db.execute('UPDATE people SET progress=max(0,progress-?) WHERE id=?',(setback,pid))
        db.execute('''UPDATE cultivation_foundations SET strain=min(100,strain+?),
            prepared=NULL,retry_after=? WHERE person=?''',(setback,year+3+setback//15,pid))
        record(db,year,'tribulation_setback',pid,f'Realm {realm+1} tribulation failed; lost {setback} progress')
    imprints.form(db,seed,year,pid,progress if success else min(progress,setback))
    return success


def step(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    lifespan=get(db,'realm-lifespan')
    advanced=basic(db,year,lifespan)
    recover(db,year)
    for row in candidates(db,year):
        advanced+=int(attempt(db,year,seed,lifespan,row))
    return advanced


def inspect(db, pid):
    foundation=db.execute('SELECT quality,strain,prepared,retry_after FROM cultivation_foundations WHERE person=?',
                          (pid,)).fetchone()
    if foundation:
        quality,strain,prepared,due=foundation
        print(f'Foundation {quality}/100 | strain {strain}/100'
              + (f' | prepared in year {prepared}' if prepared is not None else '')
              + (f' | retry after year {due}' if due else ''))
    else:
        print('No high-realm foundation recorded.')
    for year,realm,chance,roll,result,quality,strain,qi,mastery,helped in db.execute('''SELECT
        year,target,chance,roll,outcome,foundation,strain,qi,mastery,assistance
        FROM breakthrough_attempts WHERE person=? ORDER BY year DESC LIMIT 15''',(pid,)):
        print(f'Year {year} | realm {realm} | {result} | roll {roll}/{chance} | foundation {quality} '
              f'| strain {strain} | qi {qi} | mastery {mastery} | assistance {helped}')
