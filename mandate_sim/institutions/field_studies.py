"""Local studies derived from documented outcomes, with bounded analytical labor."""

from mandate_sim import research
from mandate_sim.economy import labor_capacity
from mandate_sim.runtime.registry import page_rows


SCHEMA = """
CREATE TABLE applied_studies(
    id INTEGER PRIMARY KEY, site INTEGER NOT NULL REFERENCES settlements(id), discipline TEXT NOT NULL,
    question TEXT NOT NULL, version INTEGER NOT NULL, project INTEGER NOT NULL UNIQUE REFERENCES research_projects(id),
    predecessor INTEGER REFERENCES applied_studies(id), UNIQUE(site,discipline,question,version)
);
CREATE TABLE applied_observations(
    id INTEGER PRIMARY KEY, study INTEGER NOT NULL REFERENCES applied_studies(id),
    source_type TEXT NOT NULL, source_id INTEGER NOT NULL, observed INTEGER NOT NULL,
    analyst INTEGER NOT NULL REFERENCES people(id), method TEXT NOT NULL,
    outcome INTEGER NOT NULL CHECK(outcome BETWEEN -100 AND 100),
    UNIQUE(source_type,source_id)
);
CREATE INDEX applied_observations_by_study ON applied_observations(study,analyst,observed);
CREATE TABLE applied_conclusions(
    study INTEGER PRIMARY KEY REFERENCES applied_studies(id), reviewed INTEGER NOT NULL,
    examples INTEGER NOT NULL, independent INTEGER NOT NULL,
    mean_effect INTEGER NOT NULL CHECK(mean_effect BETWEEN -100 AND 100),
    spread INTEGER NOT NULL CHECK(spread BETWEEN 0 AND 200),
    method TEXT NOT NULL, disposition TEXT NOT NULL
);
"""


def observe(db, year, site, discipline, question, method, source_type, source_id, outcome, trades,
            *, exclude=(), required=3, duration=8):
    """Observe.

    Parameters: db, year, site, discipline, question, method, source_type, source_id, outcome, trades, exclude, required, duration.
    """
    if not trades or not 2 <= required <= 12 or duration < 1 or not -100 <= outcome <= 100:
        raise ValueError('Invalid field study parameters')
    if db.execute('SELECT 1 FROM applied_observations WHERE source_type=? AND source_id=?',
                  (source_type, source_id)).fetchone():
        return
    prior = db.execute("""SELECT
        s.id,
        s.version,
        s.project,
        p.state
    FROM applied_studies s
        JOIN research_projects p ON p.id=s.project WHERE s.site=? AND s.discipline=? AND s.question=?
        ORDER BY s.version DESC LIMIT 1""", (site, discipline, question)).fetchone()
    study, version, project, state = prior or (None, 0, None, None)
    placeholders = ','.join('?' for _ in trades)
    candidates = db.execute(f"""SELECT p.id,p.comprehension,r.qualified FROM people p
        JOIN professions r ON r.person=p.id WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=16
          AND r.profession IN ({placeholders})
          AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY (SELECT count(*) FROM applied_observations a WHERE a.study=? AND a.analyst=p.id),
                 r.qualified DESC,p.comprehension DESC,p.id LIMIT 16""", (site, year, *trades, study)).fetchall()
    staff = {person: (skill, qualified)
             for person, skill, qualified in candidates if person not in exclude}
    slots = labor_capacity.service_slots(db, year, staff, 'research analysis', 8)
    if not slots:
        return
    analyst = slots[0]
    if state != 'open':
        project = db.execute("""INSERT INTO research_projects(site,kind,target,title,opened,deadline,
            required_evidence,state) VALUES(?,'process',0,?,?,?,?,'open')""",
                             (site, f'{discipline} | {question}', year, year + duration, required)).lastrowid
        study = db.execute("""INSERT INTO applied_studies(site,discipline,question,version,project,predecessor)
            VALUES(?,?,?,?,?,?)""", (site, discipline, question, version + 1, project, study)).lastrowid
        db.execute('UPDATE research_projects SET target=? WHERE id=?',
                   (-8_000_000_000 - study, project))
    if not db.execute("""SELECT 1 FROM research_members WHERE project=? AND person=?
            AND departed IS NULL""", (project, analyst)).fetchone():
        if not research.join(db, project, analyst, year, 'contributor' if state == 'open' else 'lead',
                             f'local review of {discipline}'):
            raise ValueError('Study analyst eligibility changed')
    observation = db.execute("""INSERT INTO applied_observations
        (study,source_type,source_id,observed,analyst,method,outcome) VALUES(?,?,?,?,?,?,?)""",
                             (study, source_type, source_id, year, analyst, method, outcome)).lastrowid
    skill, qualified = staff[analyst]
    confidence = min(90, 28 + skill // 3 + qualified * 12)
    if not research.evidence(db, project, analyst, 'field observation', observation, year,
                             f'{method} | observed change {outcome:+d} | descriptive evidence', confidence):
        raise ValueError('Observation rejected by open study')
    labor_capacity.record_service(db, year, analyst, 'research analysis',
                                  'field observation', observation)
    return observation


def conclude(db, year):
    """Conclude.

    Parameters: db, year.
    """
    for study, required in db.execute("""SELECT
        s.id,
        p.required_evidence
    FROM applied_studies s
            JOIN research_projects p ON p.id=s.project
            WHERE p.state='completed' AND p.closed=? AND NOT EXISTS(
                SELECT 1 FROM applied_conclusions c WHERE c.study=s.id) ORDER BY s.id""", (year,)).fetchall():
        rows = db.execute("""SELECT method,count(*),count(DISTINCT analyst),
            sum(outcome),max(outcome)-min(outcome) FROM applied_observations
            WHERE study=? GROUP BY method ORDER BY count(*) DESC,method""", (study,)).fetchall()
        if not rows:
            continue
        method, count, voices, total, spread = rows[0]
        mean = abs(total) // count * (1 if total >= 0 else -1)
        if count < required or voices < 2 or spread > 45:
            result = 'uncertain'
        elif mean > 0:
            result = 'promising'
        else:
            result = 'no demonstrated benefit'
        db.execute('INSERT INTO applied_conclusions VALUES(?,?,?,?,?,?,?,?)',
                   (study, year, count, voices, mean, spread, method, result))


def known(db, person, site, discipline, question, year):
    """Return a reviewed finding only to an actual participant."""
    return db.execute("""SELECT
        s.id,
        c.method,
        c.disposition,
        c.examples,
        c.spread
    FROM applied_studies s JOIN applied_conclusions c ON c.study=s.id
        WHERE s.site=? AND s.discipline=? AND s.question=? AND c.reviewed<=?
          AND EXISTS(SELECT 1 FROM research_members m WHERE m.project=s.project AND m.person=?
              AND m.joined<=c.reviewed AND (m.departed IS NULL OR m.departed>=c.reviewed))
        ORDER BY c.reviewed DESC,s.id DESC LIMIT 1""", (site, discipline, question, year, person)).fetchone()


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for row in page_rows(db, """SELECT s.id,s.discipline,s.question,s.version,s.project,s.predecessor,
        p.state,c.reviewed,c.method,c.examples,c.independent,c.mean_effect,c.spread,c.disposition
        FROM applied_studies s JOIN research_projects p ON p.id=s.project
        LEFT JOIN applied_conclusions c ON c.study=s.id WHERE s.site=? ORDER BY s.id DESC""", (site,), page):
        study, discipline, question, version, project, prior, state, year, method, count, voices, mean, spread, result = row
        print(f'Study #{study} | {discipline} | {question} v{version} | prior {prior or "-"}')
        print(f'  Project #{project} | {state}')
        if year is not None:
            print(f'  Review {year} | {method} | {result} | {count} records, {voices} analysts')
            print(f'  Observed mean {mean:+d} | range width {spread}')
