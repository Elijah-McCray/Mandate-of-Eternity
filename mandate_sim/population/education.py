"""Local apprenticeships with individual mentors and persistent occupational training."""

from mandate_sim.world.civilization import record
from mandate_sim.population import apprentice_transfers


SCHEMA = """
CREATE TABLE apprenticeships(
    student INTEGER PRIMARY KEY REFERENCES people(id), mentor INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), profession TEXT NOT NULL,
    started INTEGER NOT NULL, due INTEGER NOT NULL, ended INTEGER,
    result TEXT CHECK(result IN ('qualified','interrupted')),
    CHECK(student<>mentor),
    CHECK((ended IS NULL AND result IS NULL) OR (ended IS NOT NULL AND result IS NOT NULL))
);
CREATE INDEX active_students_by_mentor ON apprenticeships(mentor) WHERE ended IS NULL;
CREATE INDEX apprenticeship_due ON apprenticeships(due,student) WHERE ended IS NULL;
"""


def progress(db, year):
    apprentice_transfers.step(db,year)
    rows=db.execute('''SELECT a.student,a.mentor,a.profession,a.due,s.home,s.death,m.home,m.death,
            EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person IN (s.id,m.id) AND i.resolved IS NULL),
            EXISTS (SELECT 1 FROM apprentice_transfers t WHERE t.student=a.student
                AND t.settled=? AND t.outcome='expired')
        FROM apprenticeships a JOIN people s ON s.id=a.student JOIN people m ON m.id=a.mentor
        WHERE a.ended IS NULL AND (a.due<=? OR s.death IS NOT NULL OR m.death IS NOT NULL OR s.home<>m.home
            OR EXISTS (SELECT 1 FROM apprentice_transfers t WHERE t.student=a.student AND t.settled=?))
          AND NOT EXISTS (SELECT 1 FROM apprentice_transfers t WHERE t.student=a.student AND t.settled IS NULL)
        ORDER BY a.student''',(year,year,year)).fetchall()
    for student,mentor,profession,due,home,death,mentor_home,mentor_death,ill,expired in rows:
        if expired or death is not None or mentor_death is not None or home!=mentor_home:
            finish(db,year,student,mentor,profession,'interrupted')
        elif due>year:
            continue
        elif ill:
            db.execute('UPDATE apprenticeships SET due=? WHERE student=?',(year+1,student))
        else:
            finish(db,year,student,mentor,profession,'qualified')


def finish(db, year, student, mentor, profession, result):
    db.execute('UPDATE apprenticeships SET ended=?,result=? WHERE student=?',(year,result,student))
    record(db,year,f'apprenticeship_{result}',student,
           f'{profession.title()} apprenticeship with person #{mentor} {result}')


def recruit(db, year, salt):
    db.execute('''CREATE TEMP TABLE IF NOT EXISTS teaching_pool(
        home INTEGER, profession TEXT, person INTEGER, PRIMARY KEY(home,profession,person)
    )''')
    db.execute('DELETE FROM teaching_pool')
    db.execute('''INSERT INTO teaching_pool
        WITH available AS (
            SELECT p.home,f.profession,p.id,row_number() OVER (
                PARTITION BY p.home,f.profession
                ORDER BY f.qualified DESC,p.comprehension DESC,(p.id*7919+?)%100003,p.id
            ) AS priority
            FROM people p JOIN professions f ON f.person=p.id JOIN settlements s ON s.id=p.home
            WHERE p.death IS NULL AND s.shortage=0 AND ?-p.birth BETWEEN 24 AND 65
              AND (SELECT count(*) FROM apprenticeships a WHERE a.mentor=p.id AND a.ended IS NULL)<2
              AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ) SELECT home,profession,id FROM available WHERE priority<=32''',(salt,year))
    for sid,population,school in db.execute('''SELECT s.id,s.population,coalesce(f.condition,0)
        FROM settlements s LEFT JOIN civic_facilities f ON f.settlement=s.id
            AND f.building='Trade School' AND f.closed IS NULL
        WHERE s.shortage=0 AND s.population>=12 ORDER BY s.id''').fetchall():
        openings=max(1,population//110)+school*population//22000
        students=db.execute('''SELECT p.id,f.profession,p.mother,p.father
            FROM people p JOIN professions f ON f.person=p.id LEFT JOIN academic_profiles a ON a.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 14 AND 19
              AND NOT EXISTS (SELECT 1 FROM apprenticeships a WHERE a.student=p.id)
            ORDER BY coalesce(a.literacy,0)/25 DESC,(p.id*73553+?*43)%100003,p.id LIMIT ?''',
            (sid,year,salt,openings)).fetchall()
        for student,preferred,mother,father in students:
            # Drive the join from the bounded shortlist. Starting from the
            # settlement index would scan local residents for every student.
            candidate=db.execute('''WITH shortlist AS (
                    SELECT person FROM teaching_pool WHERE home=? AND profession=?
                    UNION SELECT id FROM people WHERE id IN (?,?)
                )
                SELECT p.id,f.profession FROM shortlist l
                CROSS JOIN people p ON p.id=l.person
                CROSS JOIN professions f ON f.person=p.id
                WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 24 AND 65
                  AND (SELECT count(*) FROM apprenticeships a WHERE a.mentor=p.id AND a.ended IS NULL)<2
                  AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
                ORDER BY (p.id IN (?,?)) DESC, (f.profession=?) DESC, f.qualified DESC,
                         p.comprehension DESC,p.id LIMIT 1''',
                (sid,preferred,mother,father,sid,year,mother or 0,father or 0,preferred)).fetchone()
            if candidate is None:
                continue
            mentor,profession=candidate
            duration=3 if profession in ('healer','artisan','scribe') else 2
            db.execute('''INSERT INTO apprenticeships(student,mentor,settlement,profession,started,due)
                VALUES(?,?,?,?,?,?)''',(student,mentor,sid,profession,year,year+duration))
            record(db,year,'apprenticeship_started',student,
                   f'Started training as {profession} with person #{mentor} in settlement #{sid}')


def inspect_person(db, pid):
    row=db.execute('''SELECT mentor,profession,started,due,ended,result FROM apprenticeships
        WHERE student=?''',(pid,)).fetchone()
    if row:
        mentor,profession,started,due,ended,result=row
        print(f'{profession.title()} apprenticeship with person #{mentor} since {started}'
              + (f' | {result} in {ended}' if result else f' | due {due}'))
        apprentice_transfers.inspect(db,pid)


def inspect(db, sid, page=1):
    rows=db.execute('''SELECT a.student,p.name,a.mentor,a.profession,a.started,a.due,a.ended,a.result
        FROM apprenticeships a JOIN people p ON p.id=a.student WHERE a.settlement=?
        ORDER BY a.started DESC,a.student DESC LIMIT 30 OFFSET ?''',(sid,(page-1)*30)).fetchall()
    if not rows:
        print('No matching apprenticeships.')
    for student,name,mentor,profession,started,due,ended,result in rows:
        print(f'#{student} {name} | {profession} with #{mentor} | started {started}'
              + (f' | {result} in {ended}' if result else f' | due {due}'))
