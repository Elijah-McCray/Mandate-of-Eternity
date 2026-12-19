"""Shared, evidence based research across cultivation and civic production."""

from mandate_sim.runtime import scheduler, tasks
from mandate_sim.economy import labor_capacity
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

EXPERIMENT_SCHEMA = """
CREATE TABLE research_experiments(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES settlements(id),
    discipline TEXT NOT NULL CHECK(discipline IN ('alchemy','talisman','environmental recovery')),
    subject TEXT NOT NULL,
    protocol TEXT NOT NULL,
    created INTEGER NOT NULL
);
CREATE INDEX research_experiment_subject ON research_experiments(site,discipline,subject,id DESC);
CREATE TABLE research_experiment_projects(
    experiment INTEGER NOT NULL REFERENCES research_experiments(id),
    project INTEGER NOT NULL UNIQUE REFERENCES research_projects(id),
    PRIMARY KEY(experiment,project)
);
CREATE INDEX experiment_projects_by_project ON research_experiment_projects(project,experiment);
CREATE TABLE research_experiment_sources(
    id INTEGER PRIMARY KEY,
    experiment INTEGER NOT NULL REFERENCES research_experiments(id),
    source_type TEXT NOT NULL CHECK(source_type IN ('batch','use')),
    source_id INTEGER NOT NULL,
    observer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100),
    finding TEXT NOT NULL,
    UNIQUE(experiment,source_type,source_id)
);
CREATE INDEX experiment_evidence_history ON research_experiment_sources(experiment,year DESC,id DESC);
"""

CLINICAL_SCHEMA = """
CREATE TABLE clinical_studies(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES settlements(id),
    illness TEXT NOT NULL,
    protocol TEXT NOT NULL,
    created INTEGER NOT NULL
);
CREATE INDEX clinical_study_subject ON clinical_studies(site,illness,id DESC);
CREATE TABLE clinical_study_projects(
    study INTEGER NOT NULL REFERENCES clinical_studies(id),
    project INTEGER NOT NULL UNIQUE REFERENCES research_projects(id),
    PRIMARY KEY(study,project)
);
CREATE INDEX clinical_project_lookup ON clinical_study_projects(project,study);
CREATE TABLE clinical_study_cases(
    id INTEGER PRIMARY KEY,
    study INTEGER NOT NULL REFERENCES clinical_studies(id),
    episode INTEGER NOT NULL REFERENCES illness_episodes(id),
    healer INTEGER NOT NULL REFERENCES people(id),
    analyst INTEGER NOT NULL REFERENCES people(id),
    observed INTEGER NOT NULL,
    began INTEGER NOT NULL,
    resolved INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('recovered','died')),
    age_at_onset INTEGER NOT NULL CHECK(age_at_onset>=0),
    UNIQUE(study,episode)
);
CREATE INDEX clinical_case_history ON clinical_study_cases(study,resolved DESC,id DESC);
"""

HERB_ECOLOGY_SCHEMA = """
CREATE TABLE herb_ecology_studies(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES settlements(id),
    herb TEXT NOT NULL,
    protocol TEXT NOT NULL,
    created INTEGER NOT NULL
);
CREATE INDEX herb_ecology_subject ON herb_ecology_studies(site,herb,id DESC);
CREATE TABLE herb_ecology_projects(
    study INTEGER NOT NULL REFERENCES herb_ecology_studies(id),
    project INTEGER NOT NULL UNIQUE REFERENCES research_projects(id),
    PRIMARY KEY(study,project)
);
CREATE INDEX herb_ecology_project_lookup ON herb_ecology_projects(project,study);
CREATE TABLE herb_ecology_observations(
    id INTEGER PRIMARY KEY,
    study INTEGER NOT NULL REFERENCES herb_ecology_studies(id),
    site INTEGER NOT NULL,
    year INTEGER NOT NULL,
    herb TEXT NOT NULL,
    analyst INTEGER NOT NULL REFERENCES people(id),
    gathered INTEGER NOT NULL CHECK(gathered>=0),
    wild_remaining INTEGER NOT NULL CHECK(wild_remaining>=0),
    stored INTEGER NOT NULL CHECK(stored>=0),
    capacity INTEGER NOT NULL CHECK(capacity>0),
    qi INTEGER NOT NULL CHECK(qi BETWEEN 0 AND 100),
    field_condition INTEGER NOT NULL CHECK(field_condition BETWEEN 0 AND 100),
    pollution INTEGER NOT NULL CHECK(pollution BETWEEN 0 AND 100),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    method TEXT NOT NULL,
    UNIQUE(study,year),
    FOREIGN KEY(site,year,herb) REFERENCES herbal_years(settlement,year,herb)
);
CREATE INDEX herb_ecology_history ON herb_ecology_observations(study,year DESC,id DESC);
"""

FORMATION_RESEARCH_SCHEMA = """
CREATE TABLE formation_research_studies(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES settlements(id),
    pattern TEXT NOT NULL,
    protocol TEXT NOT NULL,
    created INTEGER NOT NULL
);
CREATE INDEX formation_study_subject ON formation_research_studies(site,pattern,id DESC);
CREATE TABLE formation_study_projects(
    study INTEGER NOT NULL REFERENCES formation_research_studies(id),
    project INTEGER NOT NULL UNIQUE REFERENCES research_projects(id),
    PRIMARY KEY(study,project)
);
CREATE INDEX formation_study_project_lookup ON formation_study_projects(project,study);
CREATE TABLE formation_study_observations(
    id INTEGER PRIMARY KEY,
    study INTEGER NOT NULL REFERENCES formation_research_studies(id),
    formation INTEGER NOT NULL REFERENCES formations(id),
    survey_year INTEGER NOT NULL,
    survey_confidence INTEGER NOT NULL CHECK(survey_confidence BETWEEN 0 AND 100),
    observed INTEGER NOT NULL,
    analyst INTEGER NOT NULL REFERENCES people(id),
    site_fit INTEGER NOT NULL CHECK(site_fit BETWEEN 0 AND 100),
    strength INTEGER NOT NULL CHECK(strength>0),
    integrity INTEGER NOT NULL CHECK(integrity BETWEEN 0 AND 100),
    training INTEGER NOT NULL,
    harvest INTEGER NOT NULL,
    healing INTEGER NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    method TEXT NOT NULL,
    UNIQUE(formation,observed)
);
CREATE INDEX formation_study_history ON formation_study_observations(study,observed DESC,id DESC);
"""

FORECAST_RESEARCH_SCHEMA = """
CREATE INDEX forecast_resolved_research ON sky_forecasts(resolved,settlement,target_year)
    WHERE resolved IS NOT NULL;
CREATE TABLE forecast_research_studies(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES settlements(id),
    created INTEGER NOT NULL,
    protocol TEXT NOT NULL
);
CREATE TABLE forecast_study_projects(
    study INTEGER PRIMARY KEY REFERENCES forecast_research_studies(id),
    project INTEGER NOT NULL UNIQUE REFERENCES research_projects(id)
);
CREATE TABLE forecast_study_observations(
    id INTEGER PRIMARY KEY,
    study INTEGER NOT NULL REFERENCES forecast_research_studies(id),
    settlement INTEGER NOT NULL,
    target_year INTEGER NOT NULL,
    issued INTEGER NOT NULL,
    conjunction INTEGER NOT NULL CHECK(conjunction BETWEEN 0 AND 100),
    observed INTEGER NOT NULL,
    expected_moisture INTEGER NOT NULL,
    expected_temperature INTEGER NOT NULL,
    actual_moisture INTEGER NOT NULL,
    actual_temperature INTEGER NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    basis_years INTEGER NOT NULL CHECK(basis_years BETWEEN 0 AND 5),
    error INTEGER NOT NULL CHECK(error>=0),
    analyst INTEGER NOT NULL REFERENCES people(id),
    method TEXT NOT NULL,
    UNIQUE(study,settlement,target_year),
    FOREIGN KEY(settlement,target_year) REFERENCES sky_forecasts(settlement,target_year),
    CHECK(observed>=target_year),
    CHECK(error=abs(expected_moisture-actual_moisture)+abs(expected_temperature-actual_temperature))
);
CREATE INDEX forecast_research_timeline ON forecast_study_observations(study,target_year DESC,id);
"""

FAUNA_RESEARCH_SCHEMA = """
CREATE TABLE fauna_ecology_studies(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES settlements(id),
    species TEXT NOT NULL,
    created INTEGER NOT NULL,
    protocol TEXT NOT NULL
);
CREATE TABLE fauna_study_projects(
    study INTEGER PRIMARY KEY REFERENCES fauna_ecology_studies(id),
    project INTEGER NOT NULL UNIQUE REFERENCES research_projects(id)
);
CREATE TABLE fauna_ecology_observations(
    id INTEGER PRIMARY KEY,
    study INTEGER NOT NULL REFERENCES fauna_ecology_studies(id),
    site INTEGER NOT NULL,
    species TEXT NOT NULL,
    year INTEGER NOT NULL,
    population INTEGER NOT NULL CHECK(population>=0),
    recruits INTEGER NOT NULL CHECK(recruits>=0),
    losses INTEGER NOT NULL CHECK(losses>=0),
    collected INTEGER NOT NULL CHECK(collected>=0),
    potential INTEGER NOT NULL CHECK(potential>0),
    disturbance INTEGER NOT NULL CHECK(disturbance BETWEEN 0 AND 100),
    qi INTEGER NOT NULL CHECK(qi BETWEEN 0 AND 100),
    shortage INTEGER NOT NULL CHECK(shortage IN (0,1)),
    residents INTEGER NOT NULL CHECK(residents>=0),
    infrastructure INTEGER NOT NULL CHECK(infrastructure>=0),
    hazard_damage INTEGER NOT NULL CHECK(hazard_damage>=0),
    analyst INTEGER NOT NULL REFERENCES people(id),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    method TEXT NOT NULL,
    UNIQUE(study,site,species,year),
    FOREIGN KEY(site,species,year) REFERENCES habitat_years(settlement,species,year),
    FOREIGN KEY(site,species,year) REFERENCES habitat_conditions(settlement,species,year)
);
CREATE INDEX fauna_ecology_history ON fauna_ecology_observations(study,year DESC,id);
"""


def evidence(db, project, contributor, source_type, source_id, year, finding, confidence):
    """Evidence.

    Parameters: db, project, contributor, source_type, source_id, year, finding, confidence.
    """
    if not db.execute("""
        SELECT 1 FROM research_members m JOIN research_projects p ON p.id=m.project
        WHERE m.project=? AND m.person=? AND m.joined<=? AND (m.departed IS NULL OR m.departed>=?)
          AND p.state='open' AND p.opened<=?
    """, (project, contributor, year, year, year)).fetchone():
        return False
    if not 1 <= confidence <= 100:
        raise ValueError('Research confidence must be between 1 and 100')
    return bool(db.execute("""
        INSERT OR IGNORE INTO research_evidence
        (project,person,source_type,source_id,year,finding,confidence)
        VALUES(?,?,?,?,?,?,?)
    """, (project, contributor, source_type, source_id, year, finding, confidence)).rowcount)


def found_projects(db, year):
    """Found projects.

    Parameters: db, year.
    """
    rows = db.execute("""SELECT
        o.site,
        o.design,
        o.operator,
        o.quality,
        o.work,
        d.process,
        d.revision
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
        """, (site, design, f'Review {name} revision {revision}', year, year + 8)).lastrowid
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
    opened += found_restoration_studies(db, year)
    return opened


def record_technique_trial(db, work, person, site, technique, year, coherence):
    """Record technique trial.

    Parameters: db, work, person, site, technique, year, coherence.
    """
    if coherence < 65:
        return
    name = db.execute('SELECT name FROM techniques WHERE id=?', (technique,)).fetchone()[0]
    project = db.execute("""INSERT INTO research_projects(site,kind,target,title,opened,deadline,
        required_evidence,state) VALUES(?,'technique',?,?,?,?,3,'open')""",
                         (site, technique, f'Replication study: {name}', year, year + 6)).lastrowid
    db.execute("""INSERT INTO research_members(project,person,role,joined,departed,reason)
        VALUES(?,?,'lead',?,NULL,'original researcher')""", (project, person, year))
    evidence(db, project, person, 'personal technique trial', work, year,
             f'Codified {name} with form coherence {coherence}', coherence)


def found_learning_projects(db, year):
    """Open technique and curriculum studies from recorded learning evidence."""
    opened = 0
    reviews = db.execute('''SELECT
        r.id,
        r.technique,
        r.scholar,
        r.coherence_after,
        t.name,
        p.home
    FROM form_reviews r JOIN techniques t ON t.id=r.technique
        JOIN people p ON p.id=r.scholar WHERE r.year=? ORDER BY r.technique,r.id''', (year,)).fetchall()
    for source, technique, scholar, quality, name, site in reviews:
        project = db.execute('''SELECT id FROM research_projects
            WHERE kind='technique' AND target=? AND state='open' ORDER BY id LIMIT 1''',
                             (technique,)).fetchone()
        if project:
            project = project[0]
        else:
            project = db.execute('''INSERT INTO research_projects(site,kind,target,title,opened,deadline,
                required_evidence,state) VALUES(?,'technique',?,?,?, ?,2,'open')''',
                                 (site, technique, f'Technique review: {name}', year, year + 6)).lastrowid
            opened += 1
        db.execute('''INSERT OR IGNORE INTO research_members
            (project,person,role,joined,departed,reason) VALUES(?,?,'lead',?,NULL,'form reviewer')''',
                   (project, scholar, year))
        evidence(db, project, scholar, 'technique form review', source, year,
                 f'Revised {name} coherence to {quality}', quality)

    mentorship = db.execute('''SELECT
        gp.rowid,
        gp.discipleship,
        gp.gain,
        gp.mastery,
        d.technique,
        d.mentor,
        d.student,
        d.settlement,
        t.name
    FROM guided_practice gp JOIN discipleships d ON d.id=gp.discipleship
        JOIN techniques t ON t.id=d.technique
        WHERE gp.year=? AND gp.gain>0 ORDER BY d.technique,gp.rowid''', (year,)).fetchall()
    for source, discipleship, gain, mastery, technique, mentor, student, site, name in mentorship:
        project = db.execute('''SELECT id FROM research_projects
            WHERE kind='technique' AND target=? AND state='open' ORDER BY id LIMIT 1''', (technique,)).fetchone()
        if project:
            project = project[0]
        else:
            project = db.execute('''INSERT INTO research_projects(site,kind,target,title,opened,deadline,
                required_evidence,state) VALUES(?,'technique',?,?,?, ?,3,'open')''',
                                 (site, technique, f'Practice study: {name}', year, year + 6)).lastrowid
            opened += 1
        db.execute('''INSERT OR IGNORE INTO research_members
            (project,person,role,joined,departed,reason) VALUES(?,?,'lead',?,NULL,'discipleship mentor')''',
                   (project, mentor, year))
        db.execute('''INSERT OR IGNORE INTO research_members
            (project,person,role,joined,departed,reason) VALUES(?,?,'contributor',?,NULL,?)''',
                   (project, student, year, f'apprentice in discipleship #{discipleship}'))
        quality = max(1, min(100, 32 + gain * 5 + mastery // 2))
        evidence(db, project, student, 'guided practice', source, year,
                 f'Discipleship #{discipleship} advanced mastery by {gain} to {mastery}', quality)

    sessions = db.execute('''SELECT s.curriculum,s.work,w.actor,c.sect,o.home,c.version,s.ordinal,
            count(a.person),sum(a.outcome IN ('learned','improved')),avg(a.confidence)
        FROM teaching_sessions s JOIN curricula c ON c.id=s.curriculum
        JOIN organizations o ON o.id=c.sect JOIN work_orders w ON w.id=s.work
        JOIN lecture_attendance a ON a.session=s.work
        WHERE s.settled=? GROUP BY s.curriculum,s.work,w.actor,c.sect,o.home,c.version,s.ordinal
        ORDER BY s.curriculum,s.work''', (year,)).fetchall()
    for course, work, teacher, sect, site, version, module, attendees, advanced, confidence in sessions:
        project = db.execute('''SELECT id FROM research_projects
            WHERE kind='curriculum' AND target=? AND state='open' ORDER BY id LIMIT 1''',
                             (course,)).fetchone()
        if project:
            project = project[0]
        else:
            project = db.execute('''INSERT INTO research_projects(site,kind,target,title,opened,deadline,
                required_evidence,state) VALUES(?,'curriculum',?,?,?, ?,3,'open')''',
                                 (site, course, f'Curriculum #{course} version {version} learning review', year, year + 6)).lastrowid
            opened += 1
        db.execute('''INSERT OR IGNORE INTO research_members
            (project,person,role,joined,departed,reason) VALUES(?,?,'lead',?,NULL,'class instructor')''',
                   (project, teacher, year))
        quality = max(1, min(100, round(confidence)))
        finding = f'Module {module}: {advanced}/{attendees} learners advanced in lecture #{work}'
        evidence(db, project, teacher, 'lecture outcomes', work, year, finding, quality)
    return opened


def found_craft_experiments(db, year):
    """Turn recorded craft batches and field use into attributable experiment evidence."""
    candidates = []
    candidates.extend(db.execute('''SELECT 'alchemy',b.settlement,b.formula,b.id,b.brewer,b.quality,
            b.produced,b.remaining FROM alchemy_batches b
        WHERE b.made=? AND b.quality>=60 AND b.produced>0 ORDER BY b.settlement,b.formula,b.id''',
                                 (year,)).fetchall())
    candidates.extend(db.execute('''SELECT 'talisman',b.home,b.inscription,b.id,b.scribe,
            min(100,b.power*3),b.produced,b.remaining FROM talisman_batches b
        WHERE b.made=? AND b.power>=18 ORDER BY b.home,b.inscription,b.id''', (year,)).fetchall())
    for discipline, site, subject, source_id, observer, quality, produced, remaining in candidates:
        project = _experiment_project(db, year, site, discipline, subject, observer)
        finding = (f'Produced {produced}; {remaining} remained; batch quality/power {quality}. '
                   f'Inputs and origin are preserved with the batch record.')
        _experiment_evidence(db, project, discipline, subject, site, 'batch', source_id, observer, year,
                             max(1, min(100, quality)), finding)

    uses = db.execute('''SELECT 'alchemy',b.settlement,b.formula,c.rowid,c.person,c.year,
            min(100,35+c.progress*3),c.progress,b.id
        FROM tonic_consumption c JOIN alchemy_batches b ON b.id=c.batch
        WHERE c.year=? ORDER BY b.settlement,b.formula,c.batch,c.person''', (year,)).fetchall()
    uses.extend(db.execute('''SELECT 'talisman',b.home,b.inscription,u.expedition,e.leader,u.year,
            min(100,35+u.effect*2),u.effect,b.id
        FROM talisman_use u JOIN talisman_batches b ON b.id=u.batch
        JOIN expeditions e ON e.id=u.expedition
        WHERE u.year=? ORDER BY b.home,b.inscription,u.expedition''', (year,)).fetchall())
    for discipline, site, subject, source_id, observer, observed_year, quality, effect, batch in uses:
        project = _experiment_project(db, year, site, discipline, subject, observer)
        finding = (f'Observed use of batch #{batch}; measured effect {effect}; '
                   f'quality score {quality}.')
        _experiment_evidence(db, project, discipline, subject, site, 'use', source_id, observer,
                             observed_year, max(1, min(100, quality)), finding)


def found_clinical_studies(db, year):
    """Record descriptive treatment outcomes without treating association as causation."""
    cases = db.execute('''SELECT t.settlement,e.illness,e.id,t.healer,e.began,e.resolved,
            e.outcome,e.began-p.birth
        FROM treatments t JOIN illness_episodes e ON e.id=t.episode
        JOIN people p ON p.id=e.person
        WHERE e.resolved=? AND e.outcome IN ('recovered','died') AND t.healer IS NOT NULL
        ORDER BY t.settlement,e.illness,t.healer,e.id''', (year,)).fetchall()
    opened = 0
    for site, illness, episode, healer, began, resolved, outcome, age in cases:
        candidates = db.execute('''SELECT p.id FROM people p JOIN professions r ON r.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=16
              AND r.profession IN ('healer','scribe')
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
            ORDER BY r.qualified DESC,p.comprehension DESC,p.id''', (site, year)).fetchall()
        available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                                 'research analysis', 8)
        if not available:
            continue
        analyst = available[0]
        study = db.execute('''SELECT
            s.id,
            x.project
        FROM clinical_studies s
            JOIN clinical_study_projects x ON x.study=s.id
            JOIN research_projects p ON p.id=x.project
            WHERE s.site=? AND s.illness=? AND p.state='open'
            ORDER BY p.opened DESC,p.id DESC LIMIT 1''', (site, illness)).fetchone()
        if study:
            study_id, project = study
        else:
            protocol = ('Descriptive review of recorded treated cases and illness outcomes, stratified by age and '
                        'duration. Treatment association is recorded; this observational series does not establish '
                        'treatment causality or compare unrecorded remedies.')
            study_id = db.execute('''INSERT INTO clinical_studies(site,illness,protocol,created)
                VALUES(?,?,?,?)''', (site, illness, protocol, year)).lastrowid
            project = db.execute('''INSERT INTO research_projects(site,kind,target,title,opened,deadline,
                required_evidence,state) VALUES(?,'process',?,?,?, ?,3,'open')''',
                                 (site, -1_000_000_000 - study_id, f'Clinical outcome study: {illness}', year, year + 7)).lastrowid
            db.execute('INSERT INTO clinical_study_projects VALUES(?,?)', (study_id, project))
            db.execute('''INSERT INTO research_members
                (project,person,role,joined,departed,reason)
                VALUES(?,?,'lead',?,NULL,'local analyst of treatment outcomes')''',
                       (project, analyst, year))
            opened += 1
        if not db.execute('''SELECT 1 FROM research_members WHERE project=? AND person=?
            AND departed IS NULL''', (project, analyst)).fetchone():
            join(db, project, analyst, year, 'contributor', 'local analyst of treatment outcomes')
        if not db.execute('''SELECT 1 FROM clinical_study_cases WHERE study=? AND episode=?''',
                          (study_id, episode)).fetchone():
            case_id = db.execute('''INSERT INTO clinical_study_cases
                (study,episode,healer,analyst,observed,began,resolved,outcome,age_at_onset)
                VALUES(?,?,?,?,?,?,?,?,?)''',
                                 (study_id, episode, healer, analyst, year, began, resolved, outcome, age)).lastrowid
            finding = (f'Treated case ended {outcome} after {resolved-began} years; '
                       f'patient age at onset {age}; treatment healer #{healer}. '
                       'Descriptive record only; no causal conclusion.')
            if not evidence(db, project, analyst, 'clinical case', case_id, year, finding, 60):
                db.execute('DELETE FROM clinical_study_cases WHERE id=?', (case_id,))
            else:
                labor_capacity.record_service(db, year, analyst, 'research analysis',
                                              'clinical case', case_id)
    return opened


def found_herb_ecology_studies(db, year):
    """Review annual herb ledgers as local, explicitly observational ecology research."""
    rows = db.execute('''SELECT
        h.settlement,
        h.herb,
        h.gathered,
        h.remaining,
        h.stored,
        p.capacity,
        s.qi,
        f.condition,
        f.pollution
    FROM herbal_years h JOIN herb_patches p
            ON p.settlement=h.settlement AND p.herb=h.herb
        JOIN settlements s ON s.id=h.settlement
        JOIN field_sources f ON f.site=h.settlement
        WHERE h.year=? ORDER BY h.settlement,h.herb''', (year,)).fetchall()
    opened = 0
    for site, herb, gathered, remaining, stored, capacity, qi, condition, pollution in rows:
        analysts = db.execute('''SELECT p.id,p.comprehension,r.qualified,
                coalesce(v.score,0)
            FROM people p JOIN professions r ON r.person=p.id
            LEFT JOIN vocational_expertise v ON v.person=p.id AND v.trade=r.profession
            WHERE p.home=? AND p.death IS NULL AND r.profession IN ('healer','farmer')
              AND (r.qualified=1 OR p.comprehension>=40)
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
            ORDER BY r.qualified DESC,coalesce(v.score,0)+p.comprehension DESC,p.id''',
                              (site,)).fetchall()
        if not analysts:
            continue
        available = labor_capacity.service_slots(db, year, [row[0] for row in analysts],
                                                 'research analysis', 8)
        if not available:
            continue
        analyst = available[0]
        _, comprehension, qualified, expertise_score = next(
            row for row in analysts if row[0] == analyst)
        study = db.execute('''SELECT
            s.id,
            x.project
        FROM herb_ecology_studies s
            JOIN herb_ecology_projects x ON x.study=s.id
            JOIN research_projects p ON p.id=x.project
            WHERE s.site=? AND s.herb=? AND p.state='open'
            ORDER BY p.opened DESC,p.id DESC LIMIT 1''', (site, herb)).fetchone()
        if study:
            study_id, project = study
            if not db.execute('''SELECT 1 FROM research_members WHERE project=? AND person=?
                AND departed IS NULL''', (project, analyst)).fetchone():
                join(db, project, analyst, year, 'contributor',
                     'reviewed annual herb ecology ledger')
        else:
            protocol = ('Longitudinal review of annual harvest, wild remainder, stored stock, and recorded site '
                        'conditions. These ledger comparisons describe co-occurring measures and do not prove '
                        'that any one condition caused a population change.')
            study_id = db.execute('''INSERT INTO herb_ecology_studies(site,herb,protocol,created)
                VALUES(?,?,?,?)''', (site, herb, protocol, year)).lastrowid
            project = db.execute('''INSERT INTO research_projects(site,kind,target,title,opened,deadline,
                required_evidence,state) VALUES(?,'process',?,?,?, ?,4,'open')''',
                                 (site, -2_000_000_000 - study_id, f'Herb ecology study: {herb}', year, year + 8)).lastrowid
            db.execute('INSERT INTO herb_ecology_projects VALUES(?,?)', (study_id, project))
            db.execute('''INSERT INTO research_members
                (project,person,role,joined,departed,reason)
                VALUES(?,?,'lead',?,NULL,'local analyst of annual herb ledgers')''',
                       (project, analyst, year))
            opened += 1
        confidence = max(1, min(100, 35 + comprehension // 2 +
                         qualified * 12 + min(25, expertise_score // 4)))
        observation = db.execute('''INSERT OR IGNORE INTO herb_ecology_observations
            (study,site,year,herb,analyst,gathered,wild_remaining,stored,capacity,qi,
             field_condition,pollution,confidence,method)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'annual harvest ledger and local field record')''',
                                 (study_id, site, year, herb, analyst, gathered, remaining, stored, capacity, qi,
                                  condition, pollution, confidence)).rowcount
        if not observation:
            continue
        observation = db.execute('SELECT last_insert_rowid()').fetchone()[0]
        finding = (f'{herb}: gathered {gathered}; wild remainder {remaining}/{capacity}; stored {stored}; '
                   f'site qi {qi}, field condition {condition}, pollution {pollution}. '
                   'Annual observational record; no single-factor causal claim.')
        if not evidence(db, project, analyst, 'herb ecology ledger', observation, year, finding, confidence):
            db.execute('DELETE FROM herb_ecology_observations WHERE id=?', (observation,))
        else:
            labor_capacity.record_service(db, year, analyst, 'research analysis',
                                          'herb ecology observation', observation)
    return opened


def found_formation_siting_studies(db, year):
    """Compare geomantic site-fit records with the formations' dated operating record."""
    rows = db.execute('''SELECT
        f.settlement,
        f.pattern,
        f.id,
        f.constructed,
        f.builder,
        s.survey_year,
        g.confidence,
        s.fit,
        f.strength,
        f.integrity,
        y.training,
        y.harvest,
        y.healing
    FROM formation_years y JOIN formations f ON f.id=y.formation
        JOIN formation_siting s ON s.formation=f.id
        JOIN geomantic_surveys g ON g.settlement=s.settlement AND g.year=s.survey_year
        WHERE y.year=? AND s.survey_year<=y.year
        ORDER BY f.settlement,f.pattern,f.id''', (year,)).fetchall()
    opened = 0
    for site, pattern, formation, constructed, builder, survey_year, survey_confidence, fit_score, strength, integrity, training, harvest, healing in rows:
        candidates = db.execute('''SELECT
            p.id,
            p.comprehension,
            r.qualified
        FROM people p
            JOIN professions r ON r.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=16 AND r.profession='scribe'
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY (p.id=?) DESC,r.qualified DESC,p.comprehension DESC,p.id''',
                                (site, year, builder)).fetchall()
        available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                                 'research analysis', 8)
        if not available:
            continue
        analyst = available[0]
        _, comprehension, qualified = next(row for row in candidates if row[0] == analyst)
        study = db.execute('''SELECT
            s.id,
            x.project
        FROM formation_research_studies s
            JOIN formation_study_projects x ON x.study=s.id
            JOIN research_projects p ON p.id=x.project
            WHERE s.site=? AND s.pattern=? AND p.state='open'
            ORDER BY p.opened DESC,p.id DESC LIMIT 1''', (site, pattern)).fetchone()
        if study:
            study_id, project = study
            if not db.execute('''SELECT 1 FROM research_members WHERE project=? AND person=?
                AND departed IS NULL''', (project, analyst)).fetchone():
                join(db, project, analyst, year, 'contributor',
                     'reviewed geomantic siting and operation records')
        else:
            protocol = ('Compare recorded geomantic fit at construction with later operating strength, integrity, '
                        'and annual outputs. The records describe site-specific association and do not isolate '
                        'the effect of siting from materials, maintenance, weather, or institutional choices.')
            study_id = db.execute('''INSERT INTO formation_research_studies(site,pattern,protocol,created)
                VALUES(?,?,?,?)''', (site, pattern, protocol, year)).lastrowid
            project = db.execute('''INSERT INTO research_projects(site,kind,target,title,opened,deadline,
                required_evidence,state) VALUES(?,'process',?,?,?, ?,3,'open')''',
                                 (site, -3_000_000_000 - study_id, f'Geomantic formation study: {pattern}', year, year + 7)).lastrowid
            db.execute('INSERT INTO formation_study_projects VALUES(?,?)', (study_id, project))
            db.execute('''INSERT INTO research_members
                (project,person,role,joined,departed,reason)
                VALUES(?,?,'lead',?,NULL,'local scribe reviewing siting records')''',
                       (project, analyst, year))
            opened += 1
        confidence = max(1, min(100, 35 + comprehension // 2 + qualified * 15))
        inserted = db.execute('''INSERT OR IGNORE INTO formation_study_observations
            (study,formation,survey_year,survey_confidence,observed,analyst,site_fit,strength,integrity,
             training,harvest,healing,confidence,method)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                              (study_id, formation, survey_year, survey_confidence, year, analyst, fit_score, strength, integrity,
                               training, harvest, healing, confidence, 'geomantic siting record and annual formation ledger')).rowcount
        if not inserted:
            continue
        observation = db.execute('SELECT last_insert_rowid()').fetchone()[0]
        finding = (f'Formation #{formation} used {pattern} site fit {fit_score} at survey confidence '
                   f'{survey_confidence}; strength {strength}, '
                   f'integrity {integrity}; annual training {training}, harvest {harvest}, healing {healing}. '
                   'Observed association only; other causes remain.')
        if not evidence(db, project, analyst, 'geomantic operation review', observation, year, finding, confidence):
            db.execute('DELETE FROM formation_study_observations WHERE id=?', (observation,))
        else:
            labor_capacity.record_service(db, year, analyst, 'research analysis',
                                          'formation study observation', observation)
    return opened


def found_forecast_research(db, year):
    """Link resolved local forecast calibration records to descriptive research."""
    forecasts = db.execute('''SELECT
        f.settlement,
        f.issued,
        f.target_year,
        f.conjunction,
        f.expected_moisture,
        f.expected_temperature,
        f.actual_moisture,
        f.actual_temperature,
        f.confidence,
        f.basis_years,
        f.error
    FROM sky_forecasts f
        WHERE f.resolved=? ORDER BY f.settlement,f.target_year''', (year,)).fetchall()
    opened = 0
    for site, issued, target, conjunction, expected_m, expected_t, actual_m, actual_t, confidence, basis, error in forecasts:
        candidates = db.execute('''SELECT p.id FROM people p JOIN professions r ON r.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=16
              AND r.profession IN ('scribe','healer')
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
            ORDER BY r.qualified DESC,p.comprehension DESC,p.id''', (site, year)).fetchall()
        available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                                 'research analysis', 8)
        if not available:
            continue
        analyst = available[0]
        row = db.execute('''SELECT
            s.id,
            x.project
        FROM forecast_research_studies s
            JOIN forecast_study_projects x ON x.study=s.id
            JOIN research_projects p ON p.id=x.project
            WHERE s.site=? AND p.state='open' ORDER BY p.opened DESC,p.id DESC LIMIT 1''', (site,)).fetchone()
        if row:
            study, project = row
        else:
            protocol = ('Descriptive calibration of recorded local moisture and temperature forecasts against later '
                        'climate measurements. Forecast error and confidence are preserved; this observational '
                        'record does not establish that celestial conditions caused weather.')
            study = db.execute('''INSERT INTO forecast_research_studies(site,created,protocol)
                VALUES(?,?,?)''', (site, year, protocol)).lastrowid
            project = db.execute('''INSERT INTO research_projects(site,kind,target,title,opened,deadline,
                required_evidence,state) VALUES(?,'process',?,?,?, ?,3,'open')''',
                                 (site, -4_000_000_000 - study, f'Local forecast calibration study at settlement #{site}', year, year + 7)).lastrowid
            db.execute('INSERT INTO forecast_study_projects VALUES(?,?)', (study, project))
            db.execute('''INSERT INTO research_members
                (project,person,role,joined,departed,reason)
                VALUES(?,?,'lead',?,NULL,'local analyst of forecast calibration')''',
                       (project, analyst, year))
            opened += 1
        if not db.execute('''SELECT 1 FROM research_members WHERE project=? AND person=?
            AND departed IS NULL''', (project, analyst)).fetchone():
            join(db, project, analyst, year, 'contributor', 'reviewed local forecast calibration')
        observation = db.execute('''INSERT OR IGNORE INTO forecast_study_observations
            (study,settlement,target_year,issued,conjunction,observed,expected_moisture,expected_temperature,
             actual_moisture,actual_temperature,confidence,basis_years,error,analyst,method)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                                 (study, site, target, issued, conjunction, year, expected_m, expected_t, actual_m, actual_t,
                                  confidence, basis, error, analyst, 'forecast compared with recorded local climate')).rowcount
        if not observation:
            continue
        observation = db.execute('SELECT last_insert_rowid()').fetchone()[0]
        finding = (f'Forecast issued {issued} for year {target} with recorded conjunction {conjunction}: '
                   f'expected moisture/temperature '
                   f'{expected_m}/{expected_t}, observed {actual_m}/{actual_t}, combined error {error}, '
                   f'confidence {confidence}, prior-year basis {basis}. Measurement calibration only; '
                   'weather causation is not inferred.')
        if not evidence(db, project, analyst, 'forecast calibration', observation, year, finding,
                        max(1, min(100, confidence))):
            db.execute('DELETE FROM forecast_study_observations WHERE id=?', (observation,))
        else:
            labor_capacity.record_service(db, year, analyst, 'research analysis',
                                          'forecast study observation', observation)
    return opened


def found_fauna_ecology_studies(db, year):
    """Record observational links between habitat conditions and local spirit-beast ecology."""
    rows = db.execute('''SELECT h.settlement,h.species,h.population,h.recruits,h.losses,h.collected,
            c.potential,c.disturbance,c.qi,c.shortage,c.residents,c.infrastructure,c.hazard_damage,
            c.pollution,c.pollution_known,
            coalesce((SELECT sum(m.units) FROM habitat_migrations m WHERE m.destination=h.settlement
                AND m.species=h.species AND m.year=h.year),0),
            coalesce((SELECT sum(m.units) FROM habitat_migrations m WHERE m.source=h.settlement
                AND m.species=h.species AND m.year=h.year),0),
            coalesce((SELECT count(*) FROM habitat_interactions i WHERE i.settlement=h.settlement
                AND i.species=h.species AND i.year=h.year),0),
            coalesce((SELECT sum(i.pressure) FROM habitat_interactions i WHERE i.settlement=h.settlement
                AND i.species=h.species AND i.relationship='competition' AND i.year=h.year),0),
            coalesce((SELECT sum(i.pressure) FROM habitat_interactions i WHERE i.settlement=h.settlement
                AND i.species=h.species AND i.relationship='predation' AND i.year=h.year),0),
            coalesce((SELECT sum(i.recruitment_effect) FROM habitat_interactions i WHERE i.settlement=h.settlement
                AND i.species=h.species AND i.year=h.year),0),
            coalesce((SELECT sum(i.loss_effect) FROM habitat_interactions i WHERE i.settlement=h.settlement
                AND i.species=h.species AND i.year=h.year),0),
            CASE WHEN EXISTS(SELECT 1 FROM habitat_interaction_years y
                WHERE y.settlement=h.settlement AND y.year=h.year) THEN 1 ELSE 0 END,
            coalesce((SELECT count(*) FROM beast_training_years t JOIN spirit_beasts b ON b.id=t.beast
                WHERE t.settlement=h.settlement AND b.species=h.species AND t.year=h.year
                  AND t.stage_after>t.stage_before),0),
            CASE WHEN EXISTS(SELECT 1 FROM habitat_interaction_years y
                WHERE y.settlement=h.settlement AND y.year=h.year) THEN 1 ELSE 0 END
        FROM habitat_years h JOIN habitat_conditions c
          ON c.settlement=h.settlement AND c.species=h.species AND c.year=h.year
        WHERE h.year=? ORDER BY h.settlement,h.species''', (year,)).fetchall()
    opened = 0
    for (site, species, population, recruits, losses, collected, potential, disturbance, qi, shortage,
            residents, infrastructure, hazard_damage, pollution, pollution_known, immigrated, emigrated,
            interaction_count, competition_pressure, predation_pressure, recruitment_effect, loss_effect,
            interactions_known, beast_advances, beast_growth_known) in rows:
        candidates = db.execute('''SELECT
            p.id,
            p.comprehension,
            r.qualified
        FROM people p
            JOIN professions r ON r.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=16
              AND r.profession IN ('farmer','scribe')
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
            ORDER BY r.qualified DESC,p.comprehension DESC,p.id''', (site, year)).fetchall()
        available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                                 'research analysis', 8)
        if not available:
            continue
        analyst = available[0]
        _, comprehension, qualified = next(row for row in candidates if row[0] == analyst)
        study = db.execute('''SELECT
            s.id,
            x.project
        FROM fauna_ecology_studies s
            JOIN fauna_study_projects x ON x.study=s.id JOIN research_projects p ON p.id=x.project
            WHERE s.site=? AND s.species=? AND p.state='open'
            ORDER BY p.opened DESC,p.id DESC LIMIT 1''', (site, species)).fetchone()
        if study:
            study_id, project = study
        else:
            protocol = ('Longitudinal observational review of recorded habitat population, recruitment, losses, '
                        'adjacent-habitat migration, predator-prey and shared-forage interactions, and naturally shed material '
                        'alongside qi, disturbance, shortages, '
                        'pollution, residents, infrastructure and hazard damage. This record reports covariation; it does not '
                        'claim a single-factor cause.')
            study_id = db.execute('''INSERT INTO fauna_ecology_studies(site,species,created,protocol)
                VALUES(?,?,?,?)''', (site, species, year, protocol)).lastrowid
            project = db.execute('''INSERT INTO research_projects(site,kind,target,title,opened,deadline,
                required_evidence,state) VALUES(?,'process',?,?,?, ?,3,'open')''',
                                 (site, -5_000_000_000 - study_id, f'Spirit habitat ecology: {species}', year, year + 7)).lastrowid
            db.execute('INSERT INTO fauna_study_projects VALUES(?,?)', (study_id, project))
            db.execute('''INSERT INTO research_members
                (project,person,role,joined,departed,reason)
                VALUES(?,?,'lead',?,NULL,'local habitat ecology analyst')''', (project, analyst, year))
            opened += 1
        if not db.execute('''SELECT 1 FROM research_members WHERE project=? AND person=?
            AND departed IS NULL''', (project, analyst)).fetchone():
            join(db, project, analyst, year, 'contributor', 'observed local spirit-beast habitat')
        confidence = max(1, min(100, 35 + comprehension // 2 + qualified * 15))
        inserted = db.execute('''INSERT OR IGNORE INTO fauna_ecology_observations
            (study,site,species,year,population,recruits,losses,collected,potential,disturbance,qi,
             shortage,residents,infrastructure,hazard_damage,analyst,confidence,method,pollution,pollution_known,
             interaction_count,competition_pressure,predation_pressure,recruitment_effect,loss_effect,interactions_known,
             beast_advances,beast_growth_known)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                              (study_id, site, species, year, population, recruits, losses, collected, potential, disturbance, qi,
                               shortage, residents, infrastructure, hazard_damage, analyst, confidence,
                               'pre-transfer interaction and final annual habitat/condition ledgers', pollution, pollution_known, interaction_count,
                               competition_pressure, predation_pressure, recruitment_effect, loss_effect, interactions_known,
                               beast_advances, beast_growth_known)).rowcount
        if not inserted:
            continue
        observation = db.execute('SELECT last_insert_rowid()').fetchone()[0]
        finding = (f'{species}: population {population}/{potential}, recruits {recruits}, losses {losses}, '
                   f'naturally shed material {collected}, migrated in/out {immigrated}/{emigrated}; '
                   f'disturbance {disturbance}, qi {qi}, shortage {shortage}, '
                   f'pollution {pollution if pollution_known else "unknown"}, '
                   f'species interactions {interaction_count} (competition pressure {competition_pressure}, '
                   f'predation pressure {predation_pressure}, recruitment effect {recruitment_effect}, '
                   f'loss effect {loss_effect}), '
                   f'awakened-beast stage advances {beast_advances}, '
                   f'residents {residents}, infrastructure {infrastructure}, hazard damage {hazard_damage}. '
                   'Observational association only.')
        if not evidence(db, project, analyst, 'fauna habitat ledger', observation, year, finding, confidence):
            db.execute('DELETE FROM fauna_ecology_observations WHERE id=?', (observation,))
        else:
            labor_capacity.record_service(db, year, analyst, 'research analysis',
                                          'fauna study observation', observation)
    return opened


def found_restoration_studies(db, year):
    """Seed observational environmental recovery studies from completed habitat restorations."""
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='restoration_projects'"
    ).fetchone():
        return 0
    rows = db.execute(
        '''SELECT
            r.id,
            r.site,
            r.year,
            r.steward,
            r.coins,
            r.wood,
            r.tools,
            r.field_relief
        FROM restoration_projects r
           WHERE r.year <= ?
             AND NOT EXISTS (
                 SELECT 1 FROM research_evidence e
                 WHERE e.source_type='habitat restoration' AND e.source_id=r.id
             )
           ORDER BY r.year DESC, r.id DESC LIMIT 6''',
        (year,),
    ).fetchall()
    opened = 0
    for proj_id, site, ryear, steward, coins, wood, tools, relief in rows:
        project = _experiment_project(
            db, year, site, 'environmental recovery', f'site:{site}', steward)
        if not project:
            continue
        species_rows = db.execute(
            'SELECT species, before, after FROM habitat_restorations WHERE project=? ORDER BY species',
            (proj_id,),
        ).fetchall()
        summary = ', '.join(f'{sp}:{b}->{a}' for sp, b, a in species_rows[:4]) or 'no species'
        finding = (
            f'Restoration #{proj_id} in year {ryear} (coins={coins}, wood={wood}, tools={tools}, '
            f'field_relief={relief}): {summary}. Observational recovery record.'
        )
        if evidence(db, project, steward, 'habitat restoration', proj_id, year, finding, 70):
            opened += 1
    return opened


def _experiment_project(db, year, site, discipline, subject, observer):
    """Experiment project.

    Parameters: db, year, site, discipline, subject, observer.
    """
    row = db.execute('''SELECT
        e.id,
        p.id
    FROM research_experiments e
        JOIN research_experiment_projects x ON x.experiment=e.id
        JOIN research_projects p ON p.id=x.project
        WHERE e.site=? AND e.discipline=? AND e.subject=? AND p.state='open'
        ORDER BY p.opened DESC,p.id DESC LIMIT 1''', (site, discipline, subject)).fetchone()
    if row:
        experiment, project = row
        joined = db.execute('''SELECT 1 FROM research_members WHERE project=? AND person=?
            AND departed IS NULL''', (project, observer)).fetchone()
        if not joined:
            join(db, project, observer, year, 'contributor', f'observed {discipline} experiment')
    else:
        protocol = (f'Repeat {subject} with recorded local inputs; compare batch quality, remaining stock, '
                    f'and documented use outcomes.' if discipline == 'alchemy' else
                    f'Repeat {subject} with recorded inscription inputs; compare batch power, remaining stock, '
                    f'and documented expedition outcomes.')
        experiment = db.execute('''INSERT INTO research_experiments(site,discipline,subject,protocol,created)
            VALUES(?,?,?,?,?)''', (site, discipline, subject, protocol, year)).lastrowid
        # Process-design targets are positive identifiers; negative targets
        # reserve a disjoint namespace for typed craft experiments.
        project = db.execute('''INSERT INTO research_projects(site,kind,target,title,opened,deadline,
            required_evidence,state) VALUES(?,'process',?,?,?, ?,3,'open')''',
                             (site, -experiment, f'{discipline.capitalize()} experiment: {subject}', year, year + 7)).lastrowid
        db.execute('INSERT INTO research_experiment_projects VALUES(?,?)', (experiment, project))
        db.execute('''INSERT INTO research_members
            (project,person,role,joined,departed,reason)
            VALUES(?,?,'lead',?,NULL,?)''',
                   (project, observer, year, f'{discipline} experiment originator'))
    return project


def _experiment_evidence(db, project, discipline, subject, site, source_type, source_id,
                         observer, year, quality, finding):
    """Experiment evidence.

    Parameters: db, project, discipline, subject, site, source_type, source_id, observer, year, quality, finding.
    """
    if not db.execute('''SELECT 1 FROM research_members m JOIN research_projects p ON p.id=m.project
        WHERE m.project=? AND m.person=? AND m.joined<=? AND (m.departed IS NULL OR m.departed>=?)
          AND p.state='open' AND p.opened<=?''', (project, observer, year, year, year)).fetchone():
        return False
    experiment = db.execute('''SELECT e.id FROM research_experiments e
        JOIN research_experiment_projects x ON x.experiment=e.id
        WHERE x.project=?''', (project,)).fetchone()[0]
    inserted = db.execute('''INSERT OR IGNORE INTO research_experiment_sources
        (experiment,source_type,source_id,observer,year,quality,finding)
        VALUES(?,?,?,?,?,?,?)''', (experiment, source_type, source_id, observer, year, quality, finding)).rowcount
    if inserted:
        source = db.execute('SELECT last_insert_rowid()').fetchone()[0]
        if not evidence(db, project, observer, f'{discipline} {source_type}', source, year, finding, quality):
            db.execute('DELETE FROM research_experiment_sources WHERE id=?', (source,))
            return False
    return bool(inserted)


def join(db, project, person, year, role, reason):
    """Join.

    Parameters: db, project, person, year, role, reason.
    """
    if role not in ('lead', 'contributor', 'apprentice'):
        raise ValueError('Research role must be lead, contributor or apprentice')
    current = db.execute("""SELECT
        p.home,
        j.site,
        p.death,
        p.birth,
        j.deadline
    FROM people p JOIN research_projects j ON j.id=? WHERE p.id=? AND j.state='open'
    """, (project, person)).fetchone()
    if not current or current[0] != current[1] or current[2] is not None or current[3] > year - 16 or year > current[4]:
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
    """Review.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity

    rows = db.execute("""
        SELECT p.id,p.site,p.kind,p.target,p.title,p.opened,p.deadline,p.required_evidence,
            count(e.id),coalesce(avg(e.confidence),0),count(DISTINCT e.person),
            (SELECT person FROM research_members m WHERE m.project=p.id AND m.role='lead'
                AND m.departed IS NULL ORDER BY joined,person LIMIT 1)
        FROM research_projects p LEFT JOIN research_evidence e ON e.project=p.id
        WHERE p.state='open' AND p.deadline<=? GROUP BY p.id ORDER BY p.deadline,p.id
    """, (year,)).fetchall()
    for project, site, kind, target, title, opened, deadline, required, observations, confidence, voices, lead in rows:
        reviewers = db.execute('''SELECT m.person FROM research_members m JOIN people p ON p.id=m.person
            WHERE m.project=? AND m.departed IS NULL AND p.death IS NULL AND p.home=?
            ORDER BY (m.role='lead') DESC,m.joined,m.person LIMIT 8''', (project, site)).fetchall()
        available = labor_capacity.service_slots(db, year, (row[0] for row in reviewers),
                                                 'research review', 4)
        if not available:
            db.execute('UPDATE research_projects SET deadline=? WHERE id=? AND state=\'open\'',
                       (year + 1, project))
            record(db, year, 'research_review_deferred', lead,
                   f'{title}: no research member had review capacity; deadline moved to {year+1}')
            continue
        reviewer = available[0]
        if observations < required or voices < 2 or confidence < 45:
            state = 'stalled'
            result = None
            decision = 'insufficient'
        else:
            # Research can document stable or failed evidence; it cannot claim
            # a successful design change without the production compiler.
            state = 'completed'
            result = _review_result(db, project, kind, target)
            decision = 'codify'
        db.execute("""
            UPDATE research_projects SET state=?,result=?,closed=? WHERE id=? AND state='open'
        """, (state, result, year, project))
        db.execute("""
            INSERT INTO research_reviews VALUES(?,?,?,?,?,?)
        """, (project, reviewer, year, observations, 'codify' if decision == 'codify' else 'reject',
              f'{voices} contributors, {observations}/{required} observations, confidence {confidence:.1f}'))
        labor_capacity.record_service(db, year, reviewer, 'research review', 'project', project)
        record(db, year, 'research_' + state, reviewer,
               f'{title}: {decision}, contributors {voices}, evidence {observations}')


def _review_result(db, project, kind, target):
    """Review result.

    Parameters: db, project, kind, target.
    """
    if kind != 'process':
        return target
    for mapping, identity in (
        ('applied_studies', 'id'),
        ('research_experiment_projects', 'experiment'),
        ('clinical_study_projects', 'study'),
        ('herb_ecology_projects', 'study'),
        ('formation_study_projects', 'study'),
        ('forecast_study_projects', 'study'),
        ('fauna_study_projects', 'study'),
    ):
        row = db.execute(f'SELECT {identity} FROM {mapping} WHERE project=?', (project,)).fetchone()
        if row:
            return row[0]
    return -target if target < 0 else target


def inspect(db, project, page):
    """Inspect.

    Parameters: db, project, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    row = db.execute("""SELECT
        site,
        kind,
        target,
        title,
        opened,
        deadline,
        required_evidence,
        state,
        result
    FROM research_projects WHERE id=?
    """, (project,)).fetchone()
    if not row:
        print('Unknown research project.')
        return
    site, kind, target, title, opened, due, need, state, result = row
    experiment = db.execute('''SELECT
        e.id,
        e.discipline,
        e.subject,
        e.protocol,
        e.created,
        e.site
    FROM research_experiments e JOIN research_experiment_projects x ON x.experiment=e.id
        WHERE x.project=?''', (project,)).fetchone()
    clinical = db.execute('''SELECT
        s.id,
        s.illness,
        s.protocol,
        s.created,
        s.site
    FROM clinical_studies s JOIN clinical_study_projects x ON x.study=s.id
        WHERE x.project=?''', (project,)).fetchone()
    ecology = db.execute('''SELECT
        s.id,
        s.herb,
        s.protocol,
        s.created,
        s.site
    FROM herb_ecology_studies s JOIN herb_ecology_projects x ON x.study=s.id
        WHERE x.project=?''', (project,)).fetchone()
    geomancy = db.execute('''SELECT
        s.id,
        s.pattern,
        s.protocol,
        s.created,
        s.site
    FROM formation_research_studies s JOIN formation_study_projects x ON x.study=s.id
        WHERE x.project=?''', (project,)).fetchone()
    forecast = db.execute('''SELECT
        s.id,
        s.protocol,
        s.created,
        s.site
    FROM forecast_research_studies s JOIN forecast_study_projects x ON x.study=s.id
        WHERE x.project=?''', (project,)).fetchone()
    fauna = db.execute('''SELECT
        s.id,
        s.species,
        s.protocol,
        s.created,
        s.site
    FROM fauna_ecology_studies s JOIN fauna_study_projects x ON x.study=s.id
        WHERE x.project=?''', (project,)).fetchone()
    if experiment:
        exp_id, discipline, subject, protocol, created, experiment_site = experiment
        print(f'#{project} {title} | {discipline} experiment: {subject} at site #{experiment_site} | {state}')
    elif clinical:
        study_id, illness, protocol, created, study_site = clinical
        print(f'#{project} {title} | descriptive clinical study: {illness} at site #{study_site} | {state}')
    elif ecology:
        study_id, herb, protocol, created, study_site = ecology
        print(f'#{project} {title} | observational herb ecology: {herb} at site #{study_site} | {state}')
    elif geomancy:
        study_id, pattern, protocol, created, study_site = geomancy
        print(f'#{project} {title} | geomantic formation study: {pattern} at site #{study_site} | {state}')
    elif forecast:
        study_id, protocol, created, study_site = forecast
        print(f'#{project} {title} | forecast calibration at site #{study_site} | {state}')
    elif fauna:
        study_id, species, protocol, created, study_site = fauna
        print(f'#{project} {title} | spirit-beast ecology: {species} at site #{study_site} | {state}')
    else:
        print(f'#{project} {title} | {kind} #{target} at site #{site} | {state}')
    evidence_count, voices, mean_confidence = db.execute('''SELECT count(*),count(DISTINCT person),
            coalesce(avg(confidence),0) FROM research_evidence WHERE project=?''', (project,)).fetchone()
    print(f'Opened {opened}, deadline {due}, evidence target {need}' +
          (f', result #{result}' if result else ''))
    if experiment:
        print(f'  Started {created}')
        print(f'  Protocol: {protocol}')
        for source_type, source_id, observer, year, quality, finding in db.execute('''SELECT
            source_type,
            source_id,
            observer,
            year,
            quality,
            finding
        FROM research_experiment_sources WHERE experiment=?
            ORDER BY year DESC,id DESC LIMIT 15 OFFSET ?''', (exp_id, (page - 1) * 15)):
            print(f'  {source_type} record #{source_id} | observer #{observer} | year {year} '
                  f'| quality {quality} | {finding}')
            if source_type == 'batch' and discipline == 'alchemy':
                inputs = db.execute('''SELECT
                    material,
                    units,
                    source_settlement,
                    certainty
                FROM alchemy_batch_inputs WHERE batch=? ORDER BY line''', (source_id,)).fetchall()
            elif source_type == 'batch' and discipline == 'talisman':
                inputs = db.execute('''SELECT
                    material,
                    units,
                    source_settlement,
                    certainty
                FROM talisman_batch_inputs WHERE batch=? ORDER BY line''', (source_id,)).fetchall()
            else:
                inputs = []
            for material, units, origin, certainty in inputs:
                print(f'    Input: {material} x{units} from settlement #{origin} ({certainty})')
    if clinical:
        print(f'  Started {created} | Protocol: {protocol}')
        for case, episode, healer, analyst, observed, began, resolved, outcome, age in db.execute('''SELECT
            id,
            episode,
            healer,
            analyst,
            observed,
            began,
            resolved,
            outcome,
            age_at_onset
        FROM clinical_study_cases WHERE study=? ORDER BY resolved DESC,id DESC LIMIT 15 OFFSET ?''',
                                                                                                  (study_id, (page - 1) * 15)):
            print(f'  Case #{case} | illness episode #{episode} | treatment healer #{healer} | analyst #{analyst} | '
                  f'{outcome} after {resolved-began} years | onset age {age} | observed {observed}')
        if db.execute('SELECT 1 FROM clinical_study_cases WHERE study=? LIMIT 1 OFFSET ?',
                      (study_id, page * 15)).fetchone():
            print(f'More cases on page {page+1}.')
    if ecology:
        print(f'  Started {created} | Protocol: {protocol}')
        for observed, analyst, gathered, remaining, stored, capacity, qi, condition, pollution, confidence, method in db.execute('''SELECT
            year,
            analyst,
            gathered,
            wild_remaining,
            stored,
            capacity,
            qi,
            field_condition,
            pollution,
            confidence,
            method
        FROM herb_ecology_observations
            WHERE study=? ORDER BY year DESC,id DESC LIMIT 15 OFFSET ?''',
                                                                                                                                 (study_id, (page - 1) * 15)):
            print(f'  Year {observed} | analyst #{analyst} | gathered {gathered} | wild {remaining}/{capacity} '
                  f'| stored {stored} | qi {qi} | condition {condition} | pollution {pollution} '
                  f'| confidence {confidence} | {method}')
        if db.execute('SELECT 1 FROM herb_ecology_observations WHERE study=? LIMIT 1 OFFSET ?',
                      (study_id, page * 15)).fetchone():
            print(f'More annual records on page {page+1}.')
    if geomancy:
        print(f'  Started {created} | Protocol: {protocol}')
        for (observation, formation, survey_year, survey_confidence, observed, analyst, fit_score, strength, integrity,
                training, harvest, healing, confidence, method) in db.execute('''SELECT
                    id,
                    formation,
                    survey_year,
                    survey_confidence,
                    observed,
                    analyst,
                    site_fit,
                    strength,
                    integrity,
                    training,
                    harvest,
                    healing,
                    confidence,
                    method
                FROM formation_study_observations WHERE study=? ORDER BY observed DESC,id DESC LIMIT 15 OFFSET ?''',
                                                                              (study_id, (page - 1) * 15)):
            print(f'  Year {observed} | formation #{formation} | survey {survey_year}, fit {fit_score} '
                  f'({survey_confidence}% confidence) '
                  f'| strength {strength}, integrity {integrity} | outputs training {training}, '
                  f'harvest {harvest}, healing {healing} | analyst #{analyst} | confidence {confidence}')
        if db.execute('SELECT 1 FROM formation_study_observations WHERE study=? LIMIT 1 OFFSET ?',
                      (study_id, page * 15)).fetchone():
            print(f'More annual records on page {page+1}.')
    if forecast:
        print(f'  Started {created} | Protocol: {protocol}')
        for (observation, site, target, issued, conjunction, observed, expected_m, expected_t, actual_m, actual_t,
                confidence, basis, error, analyst, method) in db.execute('''SELECT
                    id,
                    settlement,
                    target_year,
                    issued,
                    conjunction,
                    observed,
                    expected_moisture,
                    expected_temperature,
                    actual_moisture,
                    actual_temperature,
                    confidence,
                    basis_years,
                    error,
                    analyst,
                    method
                FROM forecast_study_observations WHERE study=?
            ORDER BY target_year DESC,id DESC LIMIT 15 OFFSET ?''', (study_id, (page - 1) * 15)):
            print(f'  Year {target} | issued {issued}, conjunction {conjunction}, resolved {observed} '
                  f'| expected {expected_m}/{expected_t}, '
                  f'actual {actual_m}/{actual_t} | error {error} | confidence {confidence}% '
                  f'from {basis} prior years | analyst #{analyst} | {method}')
        if db.execute('SELECT 1 FROM forecast_study_observations WHERE study=? LIMIT 1 OFFSET ?',
                      (study_id, page * 15)).fetchone():
            print(f'More annual records on page {page+1}.')
    if fauna:
        print(f'  Started {created} | Protocol: {protocol}')
        for (site, species, observed, population, recruits, losses, collected, potential, disturbance, qi,
                shortage, residents, infrastructure, hazard, analyst, confidence, method, pollution, pollution_known,
                immigrated, emigrated, interaction_count, competition_pressure, predation_pressure,
                recruitment_effect, loss_effect, interactions_known, beast_advances, beast_growth_known) in db.execute('''
            SELECT site,species,year,population,recruits,losses,collected,potential,disturbance,qi,
                shortage,residents,infrastructure,hazard_damage,analyst,confidence,method,pollution,pollution_known,
                coalesce((SELECT sum(m.units) FROM habitat_migrations m WHERE m.destination=o.site
                    AND m.species=o.species AND m.year=o.year),0),
                coalesce((SELECT sum(m.units) FROM habitat_migrations m WHERE m.source=o.site
                    AND m.species=o.species AND m.year=o.year),0),
                interaction_count,competition_pressure,predation_pressure,recruitment_effect,loss_effect,
                interactions_known,beast_advances,beast_growth_known
            FROM fauna_ecology_observations o WHERE study=? ORDER BY year DESC,id DESC LIMIT 15 OFFSET ?''',
                                                                                                                       (study_id, (page - 1) * 15)):
            pollution_text = f'pollution {pollution}' if pollution_known else 'pollution unknown in legacy snapshot'
            interaction_text = (f'interactions {interaction_count}: competition {competition_pressure}, '
                                f'predation {predation_pressure}, recruitment {recruitment_effect}, losses {loss_effect}'
                                if interactions_known else 'species interaction evidence unavailable in legacy snapshot')
            beast_growth_text = (f'awakened-beast stage advances {beast_advances}' if beast_growth_known
                                 else 'beast cultivation history unavailable in legacy snapshot')
            print(f'  Year {observed} | population {population}/{potential} | recruits {recruits}, losses {losses}, '
                  f'shed material {collected}, migration in/out {immigrated}/{emigrated} '
                  f'| disturbance {disturbance}, qi {qi}, shortage {shortage}, {pollution_text}, '
                  f'{interaction_text}, '
                  f'{beast_growth_text}, '
                  f'residents {residents}, infrastructure {infrastructure}, hazard damage {hazard} '
                  f'| analyst #{analyst}, confidence {confidence} | {method}')
        if db.execute('SELECT 1 FROM fauna_ecology_observations WHERE study=? LIMIT 1 OFFSET ?',
                      (study_id, page * 15)).fetchone():
            print(f'More annual records on page {page+1}.')
    print(f'Evidence: {evidence_count}/{need} observations | {voices} contributors | '
          f'mean confidence {mean_confidence:.1f}')
    for person, role, joined, departed, reason in db.execute("""SELECT
        person,
        role,
        joined,
        departed,
        reason
    FROM research_members
        WHERE project=? ORDER BY joined,person
    """, (project,)):
        print(f'  #{person} {role} since {joined}' +
              (f' until {departed}' if departed else '') + f' | {reason}')
    rows = tasks_page(db, project, page)
    if not rows:
        print(f'No evidence on page {page}.')
    for identity, person, source, source_id, year, finding, confidence in rows:
        print(f'  Evidence #{identity} by #{person} | {source} #{source_id} in {year} '
              f'| {finding} ({confidence})')
    if len(rows) == 15:
        print(f'More evidence may be available on page {page+1}.')
    for reviewer, year, evidence, decision, reason in db.execute('''SELECT
        reviewer,
        year,
        evidence,
        decision,
        reason
    FROM research_reviews WHERE project=? ORDER BY year DESC LIMIT 5''', (project,)):
        print(
            f'  Review in {year} by #{reviewer} | {decision} | {evidence} observations | {reason}')


def inspect_site(db, site, page=1):
    """Inspect site.

    Parameters: db, site, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    name = db.execute('SELECT name FROM settlements WHERE id=?', (site,)).fetchone()
    if not name:
        print('No such settlement.')
        return
    print(f'Research projects at {name[0]} (settlement #{site})')
    rows = db.execute('''SELECT p.id,p.title,
            coalesce((SELECT e.discipline||' experiment: '||e.subject
                FROM research_experiment_projects x JOIN research_experiments e ON e.id=x.experiment
                WHERE x.project=p.id),
                (SELECT s.discipline||' | '||s.question FROM applied_studies s WHERE s.project=p.id),
                (SELECT 'clinical study: '||s.illness FROM clinical_study_projects x
                    JOIN clinical_studies s ON s.id=x.study WHERE x.project=p.id),
                (SELECT 'herb ecology: '||s.herb FROM herb_ecology_projects x
                    JOIN herb_ecology_studies s ON s.id=x.study WHERE x.project=p.id),
                (SELECT 'geomancy: '||s.pattern FROM formation_study_projects x
                    JOIN formation_research_studies s ON s.id=x.study WHERE x.project=p.id),
                (SELECT 'forecast calibration' FROM forecast_study_projects x
                    JOIN forecast_research_studies s ON s.id=x.study WHERE x.project=p.id),
                (SELECT 'spirit-beast ecology: '||s.species FROM fauna_study_projects x
                    JOIN fauna_ecology_studies s ON s.id=x.study WHERE x.project=p.id),
                p.kind||' #'||p.target),
            p.opened,p.deadline,p.state,p.result,
            (SELECT count(*) FROM research_evidence e WHERE e.project=p.id),
            p.required_evidence,
            (SELECT count(*) FROM research_members m WHERE m.project=p.id AND m.departed IS NULL),
            EXISTS(SELECT 1 FROM research_partnerships t WHERE t.project=p.id AND t.ended IS NULL)
        FROM research_projects p WHERE p.site=?
        ORDER BY (p.state='open') DESC,p.deadline DESC,p.opened DESC,p.id DESC
        LIMIT 16 OFFSET ?''', (site, (page - 1) * 15)).fetchall()
    if not rows:
        print('No projects on this page.')
    for project, title, descriptor, opened, deadline, state, result, evidence, required, members, team in rows[:15]:
        status = f'{state}, result #{result}' if result is not None else state
        print(f'  #{project} {title} | {descriptor} | {status} | opened {opened}, due {deadline}')
        print(f'    Evidence {evidence}/{required} | {members} active members | '
              f'{"institutional team active" if team else "no active institutional team"}')
    if len(rows) > 15:
        print(f'More projects on page {page+1}.')


def tasks_page(db, project, page):
    """Tasks page.

    Parameters: db, project, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    return db.execute("""SELECT
        id,
        person,
        source_type,
        source_id,
        year,
        finding,
        confidence
    FROM research_evidence WHERE project=? ORDER BY year DESC,id DESC LIMIT 15 OFFSET ?
    """, (project, (page - 1) * 15)).fetchall()


def upgrade_experiment_disciplines(db):
    """Upgrade experiment disciplines.

    Parameters: db.
    """
    row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='research_experiments'").fetchone()
    if not row or "'environmental recovery'" in row[0]:
        return
    if db.in_transaction:
        raise RuntimeError('Experiment migration requires a committed connection')
    db.execute('PRAGMA foreign_keys=OFF')
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("CREATE TABLE research_experiments_new(id INTEGER PRIMARY KEY, site INTEGER NOT NULL REFERENCES settlements(id), discipline TEXT NOT NULL CHECK(discipline IN ('alchemy','talisman','environmental recovery')), subject TEXT NOT NULL, protocol TEXT NOT NULL, created INTEGER NOT NULL)")
            db.execute('INSERT INTO research_experiments_new SELECT * FROM research_experiments')
            db.execute('DROP TABLE research_experiments')
            db.execute('ALTER TABLE research_experiments_new RENAME TO research_experiments')
            db.execute(
                'CREATE INDEX research_experiment_subject ON research_experiments(site,discipline,subject,id DESC)')
            if db.execute('PRAGMA foreign_key_check').fetchone():
                raise RuntimeError('Experiment migration broke foreign keys')
    finally:
        db.execute('PRAGMA foreign_keys=ON')
