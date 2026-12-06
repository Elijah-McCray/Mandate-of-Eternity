"""Settlement schools, literacy, examinations, and teaching careers."""

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.economy.workshops import adjust
from mandate_sim.population import school_transfers
from mandate_sim.population import teacher_recruitment
from mandate_sim.population import school_meals


SCHEMA = """
CREATE TABLE schools(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    head INTEGER NOT NULL REFERENCES people(id), founded INTEGER NOT NULL, closed INTEGER,
    curriculum TEXT NOT NULL CHECK(curriculum IN ('letters','accounts','medicine','natural studies'))
);
CREATE UNIQUE INDEX active_town_school ON schools(settlement) WHERE closed IS NULL;
CREATE TABLE school_enrollment(
    person INTEGER NOT NULL REFERENCES people(id), school INTEGER NOT NULL REFERENCES schools(id),
    started INTEGER NOT NULL, finish INTEGER NOT NULL, departed INTEGER,
    learning INTEGER NOT NULL DEFAULT 0 CHECK(learning>=0), PRIMARY KEY(person,started)
);
CREATE UNIQUE INDEX current_student ON school_enrollment(person) WHERE departed IS NULL;
CREATE INDEX enrollment_by_school ON school_enrollment(school,finish,person) WHERE departed IS NULL;
CREATE TABLE academic_profiles(
    person INTEGER PRIMARY KEY REFERENCES people(id), literacy INTEGER NOT NULL CHECK(literacy BETWEEN 0 AND 100),
    educated INTEGER NOT NULL, focus TEXT NOT NULL
);
CREATE TABLE school_exams(
    person INTEGER NOT NULL REFERENCES people(id), school INTEGER NOT NULL REFERENCES schools(id),
    year INTEGER NOT NULL, score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100),
    distinction INTEGER NOT NULL CHECK(distinction IN (0,1)), PRIMARY KEY(person,school,year)
);
"""


CURRICULUM={
    'granaries':'natural studies','roads':'accounts','clinics':'medicine','workshops':'letters',
}


def choose_head(db, sid, year):
    return db.execute('''SELECT p.id,p.comprehension FROM people p JOIN professions f ON f.person=p.id
        LEFT JOIN academic_profiles a ON a.person=p.id
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 24 AND 72 AND f.profession='scribe'
          AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
        ORDER BY coalesce(a.literacy,0)+p.comprehension+12*f.qualified DESC,p.id LIMIT 1''',(sid,year)).fetchone()


def settle_heads(db, year):
    for school,sid,prior in db.execute('''SELECT s.id,s.settlement,s.head FROM schools s JOIN people p ON p.id=s.head
        WHERE s.closed IS NULL AND (p.home<>s.settlement OR p.death IS NOT NULL OR ?-p.birth>78)
        ORDER BY s.id''',(year,)).fetchall():
        next_head=choose_head(db,sid,year)
        if next_head:
            db.execute('UPDATE schools SET head=? WHERE id=?',(next_head[0],school))
            record(db,year,'school_succession',next_head[0],f'Became head of school #{school}')
        else:
            db.execute('UPDATE schools SET closed=? WHERE id=?',(year,school))
            record(db,year,'school_closed',prior,f'School #{school} closed in settlement #{sid}')


def open_schools(db, year):
    for sid,population,policy in db.execute('''SELECT s.id,s.population,c.policy FROM settlements s
        JOIN councils c ON c.settlement=s.id
        WHERE s.population>=90 AND s.shortage=0 AND (s.id+?)%5=0
          AND NOT EXISTS (SELECT 1 FROM schools d WHERE d.settlement=s.id AND d.closed IS NULL)
        ORDER BY s.id''',(year,)).fetchall():
        head=choose_head(db,sid,year)
        if not head:
            continue
        funds=max(7,population//100)
        if not db.execute('''UPDATE settlement_economy SET treasury=treasury-?
            WHERE settlement=? AND treasury>=?''',(funds,sid,funds)).rowcount:
            continue
        school=db.execute('INSERT INTO schools(settlement,head,founded,curriculum) VALUES(?,?,?,?)',
                          (sid,head[0],year,CURRICULUM[policy])).lastrowid
        record(db,year,'school_opened',head[0],f'Opened school #{school} in settlement #{sid}')


def leave(db, year):
    departures=db.execute('''UPDATE school_enrollment SET departed=? WHERE departed IS NULL AND EXISTS (
        SELECT 1 FROM people p JOIN schools s ON s.id=school_enrollment.school
        WHERE p.id=school_enrollment.person AND (p.death IS NOT NULL OR p.home<>s.settlement
            OR s.closed IS NOT NULL)) RETURNING person,school,started,finish''',(year,)).fetchall()
    school_transfers.queue_departures(db,year,departures)


def instruct(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    schools=db.execute('''SELECT s.id,s.settlement,s.head,s.curriculum,p.comprehension,t.shortage
        FROM schools s JOIN people p ON p.id=s.head JOIN settlements t ON t.id=s.settlement
        WHERE s.closed IS NULL ORDER BY s.id''').fetchall()
    for school,sid,head,focus,skill,shortage in schools:
        rows=db.execute('''SELECT e.person,e.finish,e.learning,p.comprehension FROM school_enrollment e
            JOIN people p ON p.id=e.person WHERE e.school=? AND e.departed IS NULL ORDER BY e.person''',
            (school,)).fetchall()
        if not rows:
            continue
        paper=adjust(db,sid,'paper',-1) if not shortage else False
        meals=school_meals.serve(db,school,sid,year,shortage)
        for pid,due,learning,comprehension in rows:
            rng=rng_for(seed,'school-study',school,pid,year)
            growth=5+skill//12+comprehension//15+4*int(paper)+rng.randrange(6)
            if shortage:
                growth=max(1,growth//(2 if pid in meals else 3))
            elif pid in meals:
                growth+=2
            learning+=growth
            db.execute('UPDATE school_enrollment SET learning=? WHERE person=? AND departed IS NULL',(learning,pid))
            if year>=due:
                graduate(db,year,school,pid,focus,learning,comprehension,rng)


def graduate(db, year, school, student, focus, learning, comprehension, rng):
    score=max(0,min(100,learning+comprehension//4+rng.randint(-9,7)))
    distinction=score>=75
    db.execute('UPDATE school_enrollment SET departed=? WHERE person=? AND departed IS NULL',(year,student))
    db.execute('INSERT INTO school_exams VALUES(?,?,?,?,?)',(student,school,year,score,distinction))
    db.execute('''INSERT INTO academic_profiles VALUES(?,?,?,?)
        ON CONFLICT(person) DO UPDATE SET literacy=max(academic_profiles.literacy,excluded.literacy),
        educated=excluded.educated,focus=excluded.focus''',(student,score,year,focus))
    if distinction:
        record(db,year,'school_distinction',student,f'Completed {focus} with distinction at school #{school}')


def capacity(population, facility):
    return max(2,min(40,population//200+2+facility//18))


def admit(world, year):
    db=world.db
    seed=int(world.meta('seed'))%100003
    for school,sid,population,facility in db.execute('''SELECT d.id,d.settlement,s.population,
        coalesce(c.condition,0) FROM schools d JOIN settlements s ON s.id=d.settlement
        LEFT JOIN civic_facilities c ON c.settlement=s.id AND c.building='Trade School' AND c.closed IS NULL
        WHERE d.closed IS NULL AND s.shortage=0 ORDER BY d.id''').fetchall():
        enrolled=db.execute('SELECT count(*) FROM school_enrollment WHERE school=? AND departed IS NULL',
                            (school,)).fetchone()[0]
        places=capacity(population,facility)-enrolled
        if places<=0:
            continue
        children=db.execute('''SELECT p.id FROM people p WHERE p.home=? AND p.death IS NULL
            AND ?-p.birth BETWEEN 8 AND 13
            AND NOT EXISTS (SELECT 1 FROM school_enrollment e WHERE e.person=p.id)
            ORDER BY (p.id*3779+?+?*7807)%100003,p.id LIMIT ?''',(sid,year,seed,year,places)).fetchall()
        db.executemany('INSERT INTO school_enrollment(person,school,started,finish) VALUES(?,?,?,?)',
                       ((pid,school,year,year+3) for (pid,) in children))


def step(world, year):
    settle_heads(world.db,year)
    open_schools(world.db,year)
    teacher_recruitment.step(world.db,year)
    leave(world.db,year)
    instruct(world,year)
    school_transfers.step(world.db,year,capacity)
    admit(world,year)


def literacy(db, person):
    profile=db.execute('SELECT literacy FROM academic_profiles WHERE person=?',(person,)).fetchone()
    return profile[0] if profile else 0


def inspect_person(db, pid):
    row=db.execute('SELECT literacy,educated,focus FROM academic_profiles WHERE person=?',(pid,)).fetchone()
    if row:
        print(f'Literacy {row[0]}/100 | studied {row[2]} | completed in year {row[1]}')


def inspect(db, sid):
    for school,head,year,focus,closed in db.execute('''SELECT id,head,founded,curriculum,closed
        FROM schools WHERE settlement=? ORDER BY founded DESC,id DESC LIMIT 20''',(sid,)):
        print(f'School #{school} | head #{head} | {focus} | founded {year}'
              + (f' | closed {closed}' if closed is not None else ''))
        for graduated,number,average in db.execute('''SELECT year,count(*),round(avg(score)) FROM school_exams
            WHERE school=? GROUP BY year ORDER BY year DESC LIMIT 8''',(school,)):
            print(f'  Year {graduated} | {number} exams | mean score {average:.0f}')
        school_meals.inspect(db,school)
