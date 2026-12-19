"""Sect-funded discipleships that pass on vulnerable branches of living knowledge."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.mentorship import compatible_student, enroll
from mandate_sim.institutions.sect_finance import post


SCHEMA = """
CREATE TABLE sect_instruction_grants(
    discipleship INTEGER PRIMARY KEY REFERENCES discipleships(id),
    sect INTEGER NOT NULL REFERENCES organizations(id),
    sponsored INTEGER NOT NULL, funds INTEGER NOT NULL CHECK(funds>0),
    endorsed INTEGER, settled INTEGER, UNIQUE(sect,sponsored),
    CHECK(endorsed IS NULL OR endorsed>=sponsored)
);
CREATE INDEX unsettled_instruction_grants ON sect_instruction_grants(sect,discipleship) WHERE settled IS NULL;
"""


def sponsors(db, year):
    """Sponsors.

    Parameters: db, year.
    """
    return db.execute('''SELECT
        o.id,
        o.home,
        c.doctrine,
        e.balance
    FROM organizations o
        JOIN sect_charters c ON c.organization=o.id
        JOIN sect_endowments e ON e.sect=o.id
        JOIN settlements s ON s.id=o.home
        WHERE o.kind='sect' AND o.dissolved IS NULL AND s.shortage=0
          AND c.doctrine IN ('archives','outreach','seclusion') AND e.balance>=16 AND (o.id+?)%3=0
          AND (SELECT count(*) FROM sect_instruction_grants g WHERE g.sect=o.id AND g.settled IS NULL)<2
          AND NOT EXISTS (SELECT 1 FROM sect_instruction_grants g WHERE g.sect=o.id AND g.sponsored=?)
        ORDER BY o.id''', (year, year)).fetchall()


def teachers(db, year, sect, home):
    """Teachers.

    Parameters: db, year, sect, home.
    """
    return db.execute('''SELECT p.id,k.technique,t.affinity,t.difficulty,k.mastery,
        (SELECT count(*) FROM knowledge x JOIN people q ON q.id=x.person
          JOIN memberships n ON n.person=q.id AND n.organization=?
          WHERE x.technique=t.id AND x.mastery>=58 AND q.death IS NULL) holders
        FROM memberships m JOIN people p ON p.id=m.person
        JOIN knowledge k ON k.person=p.id JOIN techniques t ON t.id=k.technique
        WHERE m.organization=? AND p.home=? AND p.death IS NULL AND p.birth<=?-23
          AND p.realm>=1 AND p.loyalty>=55 AND k.mastery>=60 AND t.lost_year IS NULL
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM mentor_retirements r
                          WHERE r.mentor=p.id AND r.retired_year<=?)
          AND (SELECT count(*) FROM discipleships d WHERE d.mentor=p.id AND d.ended IS NULL)<2
        ORDER BY holders,p.birth,k.mastery DESC,p.id,k.technique LIMIT 18''',
                      (sect, sect, home, year, year)).fetchall()


def pupils(db, year, sect, home):
    """Pupils.

    Parameters: db, year, sect, home.
    """
    return db.execute('''SELECT
        p.id,
        p.root,
        p.physique,
        p.comprehension,
        p.loyalty
    FROM memberships m JOIN people p ON p.id=m.person
        WHERE m.organization=? AND m.joined<? AND p.home=? AND p.death IS NULL
          AND p.birth BETWEEN ?-38 AND ?-15 AND (p.root>0 OR p.physique>0) AND p.loyalty>=48
          AND NOT EXISTS (SELECT 1 FROM discipleships d WHERE d.student=p.id AND (d.ended IS NULL OR d.ended>=?-5))
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY p.comprehension DESC,p.loyalty DESC,p.id LIMIT 20''',
                      (sect, year, home, year, year, year)).fetchall()


def commission(db, year):
    """Commission.

    Parameters: db, year.
    """
    for sect, home, doctrine, balance in sponsors(db, year):
        students = pupils(db, year, sect, home)
        if not students:
            continue
        for mentor, technique, affinity, difficulty, mastery, holders in teachers(db, year, sect, home):
            if doctrine != 'outreach' and holders > 2:
                break
            student = compatible_student(db, mentor, technique, affinity, difficulty, students)
            if student is None:
                continue
            fee = 6 + difficulty // 25
            if balance - fee < 8 or not post(db, sect, year, 'instruction_grant', -fee, mentor):
                break
            db.execute('''INSERT INTO personal_savings(person,amount) VALUES(?,?)
                ON CONFLICT(person) DO UPDATE SET amount=amount+excluded.amount''', (mentor, fee))
            identity = enroll(db, year, mentor, student, technique, home, mastery, 'sect sponsored')
            db.execute('INSERT INTO sect_instruction_grants(discipleship,sect,sponsored,funds) VALUES(?,?,?,?)',
                       (identity, sect, year, fee))
            record(db, year, 'sect_instruction_funded', student,
                   f'Sect #{sect} funded discipleship #{identity} to pass on technique #{technique}')
            break


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT g.discipleship,g.sect,d.student,d.result,d.ended,
        EXISTS (SELECT 1 FROM memberships m WHERE m.person=d.student AND m.organization=g.sect)
        FROM sect_instruction_grants g JOIN discipleships d ON d.id=g.discipleship
        JOIN organizations o ON o.id=g.sect WHERE g.settled IS NULL
          AND (d.ended IS NOT NULL OR o.dissolved IS NOT NULL)
        ORDER BY g.discipleship''').fetchall()
    for identity, sect, student, result, ended, member in rows:
        endorsed = year if result == 'graduated' and member else None
        db.execute('UPDATE sect_instruction_grants SET endorsed=?,settled=? WHERE discipleship=?',
                   (endorsed, year, identity))
        if endorsed is not None:
            db.execute('UPDATE sect_responsibilities SET merit=merit+6 WHERE organization=? AND person=?',
                       (sect, student))
            record(db, year, 'sect_instruction_endorsed', student,
                   f'Sect #{sect} recognized graduation from funded discipleship #{identity} in year {ended}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    settle(db, year)
    commission(db, year)


def inspect(db, sect):
    """Inspect.

    Parameters: db, sect.
    """
    for identity, year, mentor, student, technique, funds, progress, result, endorsed in db.execute('''SELECT
        d.id,
        g.sponsored,
        d.mentor,
        d.student,
        d.technique,
        g.funds,
        d.progress,
        d.result,
        g.endorsed
    FROM sect_instruction_grants g JOIN discipleships d ON d.id=g.discipleship
        WHERE g.sect=? ORDER BY g.sponsored DESC,d.id DESC LIMIT 25''', (sect,)):
        status = result or f'{progress}% progress'
        if endorsed is not None:
            status += f', endorsed in {endorsed}'
        print(f'Discipleship #{identity} | year {year} | teacher #{mentor} and pupil #{student}'
              f' | technique #{technique} | {funds} funds | {status}')
