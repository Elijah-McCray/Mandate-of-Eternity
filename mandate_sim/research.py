"""Shared, evidence based research across cultivation and civic production."""

from mandate_sim.runtime import scheduler, tasks
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE research_projects(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES settlements(id),
    kind TEXT NOT NULL CHECK(kind IN ('technique','process','curriculum')),
    target INTEGER NOT NULL,
    title TEXT NOT NULL,
    opened INTEGER NOT NULL,
    deadline INTEGER NOT NULL,
    required_evidence INTEGER NOT NULL CHECK(required_evidence BETWEEN 2 AND 12),
    state TEXT NOT NULL CHECK(state IN ('open','completed','stalled','abandoned')),
    result INTEGER,
    closed INTEGER,
    CHECK((state='open')=(closed IS NULL))
);
CREATE INDEX active_research ON research_projects(site,deadline,id) WHERE state='open';
CREATE TABLE research_members(
    project INTEGER NOT NULL REFERENCES research_projects(id),
    person INTEGER NOT NULL REFERENCES people(id),
    role TEXT NOT NULL CHECK(role IN ('lead','contributor','apprentice')),
    joined INTEGER NOT NULL,
    departed INTEGER,
    reason TEXT NOT NULL,
    PRIMARY KEY(project,person,joined)
);
CREATE UNIQUE INDEX current_research_membership ON research_members(project,person) WHERE departed IS NULL;
CREATE TABLE research_evidence(
    id INTEGER PRIMARY KEY,
    project INTEGER NOT NULL REFERENCES research_projects(id),
    person INTEGER NOT NULL REFERENCES people(id),
    source_type TEXT NOT NULL,
    source_id INTEGER NOT NULL,
    year INTEGER NOT NULL,
    finding TEXT NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    UNIQUE(project,source_type,source_id)
);
CREATE INDEX project_findings ON research_evidence(project,year,id);
CREATE TABLE research_reviews(
    project INTEGER NOT NULL REFERENCES research_projects(id),
    reviewer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    evidence INTEGER NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('continue','revise','codify','reject')),
    reason TEXT NOT NULL,
    PRIMARY KEY(project,reviewer,year)
);
"""


def evidence(db, project, contributor, source_type, source_id, year, finding, confidence):
    if not db.execute("""
        SELECT 1 FROM research_members WHERE project=? AND person=? AND departed IS NULL
    """, (project, contributor)).fetchone():
        return False
    return bool(db.execute("""
        INSERT OR IGNORE INTO research_evidence
        (project,person,source_type,source_id,year,finding,confidence)
        VALUES(?,?,?,?,?,?,?)
    """, (project, contributor, source_type, source_id, year, finding, confidence)).rowcount)


def found_projects(db, year):
    rows = db.execute("""
        SELECT o.site,o.design,o.operator,o.quality,o.work,d.process,d.revision
        FROM production_orders o JOIN process_designs d ON d.id=o.design
        WHERE o.settled=? AND o.outcome='delivered' AND o.quality>=62
        ORDER BY o.site,o.quality DESC,o.work
    """, (year,)).fetchall()
    opened = 0
    for site, design, person, quality, work, name, revision in rows:
        existing = db.execute("""
            SELECT id FROM research_projects WHERE kind='process' AND target=? AND state='open'
        """, (design,)).fetchone()
        project = existing[0] if existing else db.execute("""
            INSERT INTO research_projects(site,kind,target,title,opened,deadline,
                required_evidence,state)
            VALUES(?,'process',?,?,?, ?,3,'open')
        """, (site, design, f'Review {name} revision {revision}', year, year+8)).lastrowid
        if not existing:
            db.execute("""
                INSERT INTO research_members VALUES(?,?, 'lead', ?,NULL,'originating operator')
            """, (project, person, year))
            opened += 1
        evidence(db, project, person, 'production', work, year,
                 'successful batch', quality)
        experts = db.execute("""
            SELECT p.id,coalesce(k.theory,0),coalesce(k.precision,0)
            FROM people p JOIN professions r ON r.person=p.id
            LEFT JOIN professional_skills k ON k.person=p.id AND k.discipline=?
            WHERE p.home=? AND p.death IS NULL AND r.profession IN ('scribe','artisan','healer')
            AND p.id<>? AND (coalesce(k.theory,0)+coalesce(k.precision,0))>=18
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
            ORDER BY k.theory+k.precision DESC,p.id LIMIT 2
        """, (name, site, person)).fetchall()
        for scholar, theory, precision in experts:
            db.execute("""
                INSERT OR IGNORE INTO research_members VALUES(?,?, 'contributor', ?,NULL,?)
            """, (project, scholar, year, f'{name} theory {theory}, precision {precision}'))
    return opened


def join(db, project, person, year, role, reason):
    current = db.execute("""
        SELECT p.home,j.site,p.death,p.birth,j.deadline
        FROM people p JOIN research_projects j ON j.id=? WHERE p.id=? AND j.state='open'
    """, (project, person)).fetchone()
    if not current or current[0]!=current[1] or current[2] is not None or current[3]>year-16 or year>current[4]:
        return False
    if db.execute("""
        SELECT 1 FROM research_members WHERE project=? AND person=? AND departed IS NULL
    """, (project, person)).fetchone():
        return False
    db.execute("""
        INSERT INTO research_members VALUES(?,?,?,?,NULL,?)
    """, (project, person, role, year, reason))
    return True


def review(db, year):
    rows = db.execute("""
        SELECT p.id,p.site,p.kind,p.target,p.title,p.opened,p.deadline,p.required_evidence,
            count(e.id),coalesce(avg(e.confidence),0),count(DISTINCT e.person),
            (SELECT person FROM research_members m WHERE m.project=p.id AND m.role='lead'
                AND m.departed IS NULL ORDER BY joined,person LIMIT 1)
        FROM research_projects p LEFT JOIN research_evidence e ON e.project=p.id
        WHERE p.state='open' AND p.deadline<=? GROUP BY p.id ORDER BY p.deadline,p.id
    """, (year,)).fetchall()
    for project, site, kind, target, title, opened, deadline, required, observations, confidence, voices, lead in rows:
        if observations < required or voices < 2 or confidence < 45:
            state = 'stalled'
            result = None
            decision = 'insufficient'
        else:
            # Research can document stable or failed evidence; it cannot claim
            # a successful design change without the production compiler.
            state = 'completed'
            result = target
            decision = 'codify'
        db.execute("""
            UPDATE research_projects SET state=?,result=?,closed=? WHERE id=? AND state='open'
        """, (state, result, year, project))
        db.execute("""
            INSERT INTO research_reviews VALUES(?,?,?,?,?,?)
        """, (project, lead, year, observations, 'codify' if decision=='codify' else 'reject',
              f'{voices} contributors, {observations}/{required} observations, confidence {confidence:.1f}'))
        record(db, year, 'research_'+state, lead,
               f'{title}: {decision}, contributors {voices}, evidence {observations}')


def inspect(db, project, page):
    row = db.execute("""
        SELECT site,kind,target,title,opened,deadline,required_evidence,state,result
        FROM research_projects WHERE id=?
    """, (project,)).fetchone()
    if not row:
        print('Unknown research project.')
        return
    site, kind, target, title, opened, due, need, state, result = row
    print(f'#{project} {title} | {kind} #{target} at site #{site} | {state}')
    print(f'Opened {opened}, deadline {due}, evidence target {need}'
          + (f', result #{result}' if result else ''))
    for person, role, joined, departed, reason in db.execute("""
        SELECT person,role,joined,departed,reason FROM research_members
        WHERE project=? ORDER BY joined,person
    """, (project,)):
        print(f'  #{person} {role} since {joined}'
              + (f' until {departed}' if departed else '')+f' | {reason}')
    for identity, person, source, source_id, year, finding, confidence in tasks_page(
            db, project, page):
        print(f'  Evidence #{identity} by #{person} | {source} #{source_id} in {year} '
              f'| {finding} ({confidence})')


def tasks_page(db, project, page):
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    return db.execute("""
        SELECT id,person,source_type,source_id,year,finding,confidence
        FROM research_evidence WHERE project=? ORDER BY year DESC,id DESC LIMIT 15 OFFSET ?
    """, (project, (page-1)*15)).fetchall()
