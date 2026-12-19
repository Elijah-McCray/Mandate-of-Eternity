"""Documentary discussions of recorded teaching outcomes."""

from mandate_sim import research
from mandate_sim.runtime import scheduler, tasks, reservations
from mandate_sim.institutions.sect_finance import post
from mandate_sim.economy.workshops import adjust
from mandate_sim.world.rules import get

SCHEMA = """
CREATE TABLE colloquia(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), project INTEGER NOT NULL REFERENCES research_projects(id),
    peer INTEGER NOT NULL REFERENCES people(id), school INTEGER NOT NULL REFERENCES schools(id),
    sponsor INTEGER NOT NULL REFERENCES organizations(id), fee INTEGER NOT NULL CHECK(fee>0),
    closed INTEGER, outcome TEXT
);
CREATE UNIQUE INDEX active_colloquium ON colloquia(project) WHERE closed IS NULL;
CREATE TABLE colloquium_findings(
    id INTEGER PRIMARY KEY, work INTEGER NOT NULL REFERENCES colloquia(work),
    person INTEGER NOT NULL REFERENCES people(id), source_session INTEGER NOT NULL REFERENCES teaching_sessions(work),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100), finding TEXT NOT NULL,
    UNIQUE(work,person)
);
"""


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    if not get(db, 'documentary-colloquia'):
        return
    projects = db.execute("""SELECT
        r.id,
        r.site,
        r.target,
        c.sect
    FROM research_projects r
        JOIN curricula c ON c.id=r.target JOIN organizations o ON o.id=c.sect
        WHERE r.kind='curriculum' AND r.state='open' AND r.deadline>? AND o.dissolved IS NULL
          AND NOT EXISTS(SELECT 1 FROM colloquia q WHERE q.project=r.id AND q.closed IS NULL)
        ORDER BY r.deadline,r.id""", (year,)).fetchall()
    for project, site, course, sect in projects:
        school = db.execute(
            'SELECT id FROM schools WHERE settlement=? AND closed IS NULL', (site,)).fetchone()
        if not school:
            continue
        people = db.execute("""SELECT p.id,max(a.session) FROM people p JOIN lecture_access_evidence a
            ON a.person=p.id AND a.curriculum=? JOIN research_members m ON m.person=p.id
            WHERE m.project=? AND m.departed IS NULL AND p.home=? AND p.death IS NULL
              AND NOT EXISTS(SELECT 1 FROM away_residents x WHERE x.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id AND w.status='active')
            GROUP BY p.id ORDER BY p.comprehension DESC,p.id""", (course, project, site)).fetchall()
        if len(people) < 2:
            continue
        host, peer = people[0][0], people[1][0]
        db.execute('SAVEPOINT colloquium_plan')
        try:
            if not adjust(db, site, 'paper', -1) or not post(db, sect, year, 'colloquium escrow', -3, host):
                raise tasks.Unavailable('Unfunded discussion')
            work = tasks.start(db, actor=host, site=site, activity='discuss curriculum', slot='instruction',
                               now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR,
                               context={'project': project, 'peer': peer}, motive='compare recorded teaching outcomes')
            if not work or not reservations.acquire(db, peer, 'instruction', 'work', work, 'colloquium',
                                                    scheduler.year_tick(year), scheduler.year_tick(year + 1)):
                raise tasks.Unavailable('Participants unavailable')
            db.execute('INSERT INTO colloquia(work,project,peer,school,sponsor,fee) VALUES(?,?,?,?,?,3)',
                       (work, project, peer, school[0], sect))
        except tasks.Unavailable:
            db.execute('ROLLBACK TO colloquium_plan')
        finally:
            db.execute('RELEASE colloquium_plan')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        q.project,
        q.peer,
        q.sponsor,
        q.fee,
        r.target,
        r.state,
        s.closed
    FROM colloquia q JOIN research_projects r ON r.id=q.project JOIN schools s ON s.id=q.school
        WHERE q.work=? AND q.closed IS NULL""", (order.id,)).fetchone()
    if not row:
        return tasks.Outcome('Discussion unavailable', 'interrupted', 0)
    project, peer, sponsor, fee, course, state, closed = row
    if state != 'open' or closed is not None or tasks.obstacle(db, peer, order.site):
        return tasks.Outcome('Discussion interrupted', 'interrupted', 0)
    sources = []
    for person in (order.actor, peer):
        row = db.execute("""SELECT
            a.session,
            a.mastery_before,
            a.required_mastery,
            p.comprehension
        FROM lecture_access_evidence a JOIN people p ON p.id=a.person
            JOIN research_members m ON m.person=p.id AND m.project=? AND m.departed IS NULL
            WHERE a.person=? AND a.curriculum=? ORDER BY a.recorded DESC,a.session DESC LIMIT 1""",
                         (project, person, course)).fetchone()
        if not row:
            return tasks.Outcome('Participant lost access', 'interrupted', 0)
        sources.append((person, *row))
    for person, session, prior, required, mind in sources:
        confidence = min(95, max(15, 40 + mind // 3 - abs(required - prior) // 4))
        finding = f'Observed session #{session}: prior mastery {prior}, target {required}'
        source = db.execute("""INSERT INTO colloquium_findings(work,person,source_session,confidence,finding)
            VALUES(?,?,?,?,?)""", (order.id, person, session, confidence, finding)).lastrowid
        research.evidence(db, project, person, 'colloquium', source, year, finding, confidence)
    db.execute('UPDATE personal_savings SET amount=amount+? WHERE person=?', (fee, order.actor))
    db.execute("""INSERT OR IGNORE INTO personal_savings(person,amount) VALUES(?,?)""", (order.actor, fee))
    db.execute("UPDATE colloquia SET closed=?,outcome='held' WHERE work=?", (year, order.id))
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'").fetchone():
        from mandate_sim.society import news
        news.add_notice(db, year, order.site, 'education',
                        f'Scholarly colloquium #{order.id} compared findings on research project #{project}',
                        witness=order.actor, lifetime=5)
    return tasks.Outcome('Compared two documented learning observations')


def close(db, order, year, status, tick):
    """Close.

    Parameters: db, order, year, status, tick.
    """
    row = db.execute('SELECT peer,sponsor,fee FROM colloquia WHERE work=? AND closed IS NULL',
                     (order.id,)).fetchone()
    if not row:
        row = db.execute('SELECT peer FROM colloquia WHERE work=?', (order.id,)).fetchone()
        if row:
            reservations.release(db, row[0], 'instruction', 'work', order.id, tick, status)
        return
    peer, sect, fee = row
    if not post(db, sect, year, 'colloquium refund', fee):
        raise ValueError('Cannot refund colloquium escrow')
    db.execute('UPDATE colloquia SET closed=?,outcome=? WHERE work=?', (year, status, order.id))
    reservations.release(db, peer, 'instruction', 'work', order.id, tick, status)


def inspect(db, project, page=1):
    """Inspect.

    Parameters: db, project, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for work, peer, school, closed, outcome in db.execute("""SELECT
        work,
        peer,
        school,
        closed,
        outcome
    FROM colloquia WHERE project=? ORDER BY work DESC LIMIT 15 OFFSET ?""", (project, (page - 1) * 15)):
        print(f'Colloquium #{work} | peer #{peer} | school #{school} | {outcome or "scheduled"}')
        for person, source, confidence in db.execute("""SELECT
            person,
            source_session,
            confidence
        FROM colloquium_findings WHERE work=? ORDER BY person""", (work,)):
            print(f'  #{person} | session #{source} | confidence {confidence}')
