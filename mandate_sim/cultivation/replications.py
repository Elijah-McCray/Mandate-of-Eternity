"""Independent practice trials for locally accessible codified techniques."""

from mandate_sim.cultivation import manuscript_studies
from mandate_sim.economy import material_holds
from mandate_sim.runtime import reservations, scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE technique_replications(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    project INTEGER NOT NULL REFERENCES research_projects(id),
    practitioner INTEGER NOT NULL REFERENCES people(id),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    teacher INTEGER REFERENCES people(id), manuscript INTEGER REFERENCES manuscripts(id),
    copy_year INTEGER, roll INTEGER, chance INTEGER, observed_gain INTEGER,
    closed_tick INTEGER, outcome TEXT,
    CHECK(teacher IS NULL OR (manuscript IS NULL AND teacher<>practitioner)),
    CHECK((manuscript IS NULL)=(copy_year IS NULL)),
    CHECK((roll IS NULL)=(chance IS NULL)),
    CHECK((closed_tick IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX current_technique_replication ON technique_replications(project) WHERE closed_tick IS NULL;
CREATE UNIQUE INDEX replication_manuscript_place ON technique_replications(manuscript)
    WHERE manuscript IS NOT NULL AND closed_tick IS NULL;
CREATE INDEX technique_replication_people ON technique_replications(project,practitioner,work);
"""


def manuscript_available(db, manuscript):
    """Manuscript available.

    Parameters: db, manuscript.
    """
    return manuscript_studies.available(db, manuscript)


def source_for(db, year, site, practitioner, technique, mastery):
    """Source for.

    Parameters: db, year, site, practitioner, technique, mastery.
    """
    if mastery >= 15:
        return None, None, None
    copies = db.execute("""SELECT m.id FROM manuscripts m JOIN organizations o ON o.id=m.organization
        JOIN memberships a ON a.organization=o.id AND a.person=?
        WHERE m.technique=? AND o.home=? AND o.dissolved IS NULL AND m.expires>=?
        AND NOT EXISTS(SELECT 1 FROM manuscript_studies s WHERE s.manuscript=m.id AND s.closed_tick IS NULL)
        ORDER BY m.expires DESC,m.id""", (practitioner, technique, site, year)).fetchall()
    for manuscript, in copies:
        details = manuscript_studies.source(db, practitioner, site, manuscript, year)
        if manuscript_available(db, manuscript) and manuscript_studies.eligible(details, technique):
            return None, manuscript, details[2]
    for teacher, in db.execute("""SELECT k.person FROM knowledge k JOIN people p ON p.id=k.person
        WHERE k.technique=? AND k.mastery>=42 AND p.home=? AND p.death IS NULL AND p.id<>?
        ORDER BY k.mastery DESC,k.person LIMIT 8""", (technique, site, practitioner)):
        if not tasks.obstacle(db, teacher, site) and reservations.available(db, teacher, 'instruction'):
            return teacher, None, None
    return None


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    projects = db.execute("""SELECT
        p.id,
        p.site,
        p.target,
        t.founder,
        t.affinity,
        t.difficulty
    FROM research_projects p JOIN techniques t ON t.id=p.target
        JOIN technique_forms f ON f.technique=t.id
        WHERE p.kind='technique' AND p.state='open' AND p.deadline>? AND t.lost_year IS NULL
          AND EXISTS(SELECT 1 FROM research_evidence e WHERE e.project=p.id
              AND e.source_type='personal technique trial')
          AND NOT EXISTS(SELECT 1 FROM technique_replications r WHERE r.project=p.id AND r.closed_tick IS NULL)
          AND (SELECT count(DISTINCT r.practitioner) FROM technique_replications r
              WHERE r.project=p.id AND r.roll IS NOT NULL)<2
        ORDER BY p.deadline,p.id""", (year,)).fetchall()
    for project, site, technique, founder, affinity, difficulty in projects:
        candidates = db.execute("""SELECT p.id,coalesce(k.mastery,0)
            FROM people p LEFT JOIN knowledge k ON k.person=p.id AND k.technique=?
            WHERE p.home=? AND p.death IS NULL AND p.id IS NOT ? AND ?-p.birth>=18
              AND (p.physique>0 OR (p.root>0 AND (?=0 OR p.root=?)))
              AND p.comprehension+8*p.bone+25>=?
              AND NOT EXISTS(SELECT 1 FROM technique_replications r
                  WHERE r.project=? AND r.practitioner=p.id AND r.roll IS NOT NULL)
              AND NOT EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.id
                  AND r.released IS NULL AND (r.slot='inner practice' OR r.owner_type='research'))
            ORDER BY coalesce(k.mastery,0) DESC,p.comprehension DESC,p.id LIMIT 12""",
                                (technique, site, founder, year, affinity, affinity, difficulty, project)).fetchall()
        for practitioner, mastery in candidates:
            if tasks.obstacle(db, practitioner, site):
                continue
            source = source_for(db, year, site, practitioner, technique, mastery)
            if source is not None and start(db, year, project, site, technique, practitioner, source):
                break


def start(db, year, project, site, technique, practitioner, source):
    """Start.

    Parameters: db, year, project, site, technique, practitioner, source.
    """
    teacher, manuscript, copy_year = source
    if manuscript is not None and not manuscript_available(db, manuscript):
        return False
    now = scheduler.year_tick(year)
    duration = scheduler.DAYS_PER_YEAR // 4
    db.execute('SAVEPOINT start_technique_replication')
    try:
        work = tasks.start(db, actor=practitioner, site=site, activity='replicate technique', slot='inner practice',
                           now=now, duration=duration, context={
                               'project': project, 'technique': technique},
                           motive='independently reproduce a codified technique')
        if not work or (teacher is not None and not reservations.acquire(
                db, teacher, 'instruction', 'work', work, 'demonstrate replication source', now, now + duration)):
            raise tasks.Unavailable('Practice or source time unavailable')
        db.execute("""INSERT INTO technique_replications
            (work,project,practitioner,technique,teacher,manuscript,copy_year) VALUES(?,?,?,?,?,?,?)""",
                   (work, project, practitioner, technique, teacher, manuscript, copy_year))
        material_holds.reserve(db, work, 'paper', 1)
        return True
    except tasks.Unavailable:
        db.execute('ROLLBACK TO start_technique_replication')
        return False
    finally:
        db.execute('RELEASE start_technique_replication')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    from mandate_sim import research
    from mandate_sim.cultivation.cultivation import compatible, learn

    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT r.project,r.technique,r.teacher,r.manuscript,r.copy_year,f.coherence,
        f.efficiency,f.strain,t.affinity,t.difficulty,p.root,p.physique,p.comprehension,
        p.bone,coalesce(k.mastery,0),t.founder
        FROM technique_replications r JOIN research_projects j ON j.id=r.project
        JOIN technique_forms f ON f.technique=r.technique JOIN techniques t ON t.id=r.technique
        JOIN people p ON p.id=r.practitioner LEFT JOIN knowledge k ON k.person=p.id AND k.technique=t.id
        WHERE r.work=? AND r.practitioner=? AND r.closed_tick IS NULL AND j.state='open'
          AND j.deadline>=? AND t.lost_year IS NULL""", (order.id, order.actor, year)).fetchone()
    if row is None:
        return tasks.Outcome('Project or technique unavailable', 'interrupted', 0)
    project, technique, teacher, manuscript, copy_year, coherence, efficiency, strain, affinity, difficulty, root, physique, mind, bone, mastery, founder = row
    if founder == order.actor or not compatible(root, physique, affinity):
        return tasks.Outcome('Independent practitioner no longer eligible', 'interrupted', 0)
    source_mastery = mastery
    if teacher is not None:
        knowledge = db.execute(
            'SELECT mastery FROM knowledge WHERE person=? AND technique=?', (teacher, technique)).fetchone()
        if not knowledge or knowledge[0] < 42 or tasks.obstacle(db, teacher, order.site):
            return tasks.Outcome('Demonstration source unavailable', 'interrupted', 0)
        source_mastery = max(mastery, knowledge[0] // 2)
    elif manuscript is not None:
        details = manuscript_studies.source(db, order.actor, order.site, manuscript, year)
        if not manuscript_studies.eligible(details, technique) or details[2] != copy_year:
            return tasks.Outcome('Reserved manuscript changed or became inaccessible', 'interrupted', 0)
        source_mastery = max(25, mastery)
    elif mastery < 15:
        return tasks.Outcome('Personal knowledge unavailable', 'interrupted', 0)
    if mind + 8 * bone + source_mastery < difficulty:
        return tasks.Outcome('Practitioner cannot interpret this form', 'interrupted', 0)
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    from mandate_sim.cultivation import personal_styles
    style_eff, style_strain = personal_styles.style_bonus(db, order.actor, technique)
    eff_total = max(0, efficiency + style_eff)
    strain_total = max(0, strain + style_strain)
    chance = max(8, min(95, 32 + mind // 3 + source_mastery // 3 +
                 coherence // 5 - difficulty // 2 - strain_total // 6))
    roll = rng_for(seed, 'technique replication', project,
                   order.actor, order.started).randrange(100)
    gain = max(1, (eff_total + source_mastery) // 18) if roll < chance else 0
    if gain:
        if not mastery:
            learn(db, year, order.actor, technique, source=teacher, manuscript=manuscript)
        db.execute('UPDATE knowledge SET mastery=min(100,mastery+?) WHERE person=? AND technique=?',
                   (gain, order.actor, technique))
    db.execute('UPDATE technique_replications SET roll=?,chance=?,observed_gain=? WHERE work=?',
               (roll, chance, gain, order.id))
    db.execute("""INSERT OR IGNORE INTO research_members(project,person,role,joined,departed,reason)
        VALUES(?,?,'contributor',?,NULL,'independent practitioner')""", (project, order.actor, year))
    finding = f'Replication of technique #{technique} observed mastery gain {gain} at roll {roll}/{chance}'
    if not research.evidence(db, project, order.actor, 'technique replication', order.id, year, finding,
                             min(95, 48 + coherence // 5 + source_mastery // 5)):
        raise ValueError('Replication could not submit evidence to the active project.')
    record(db, year, 'technique_replication_observed', order.actor, f'Work #{order.id}: {finding}')
    return tasks.Outcome(finding, 'completed' if gain else 'failed')


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    material_holds.settle(db, order.id, tick, consume=status in ('completed', 'failed'))
    row = db.execute('SELECT teacher FROM technique_replications WHERE work=?',
                     (order.id,)).fetchone()
    if row and row[0] is not None:
        reservations.release(db, row[0], 'instruction', 'work', order.id, tick, status)
    db.execute('UPDATE technique_replications SET closed_tick=?,outcome=? WHERE work=? AND closed_tick IS NULL',
               (tick, status, order.id))


def inspect(db, project, page=1):
    """Inspect.

    Parameters: db, project, page.
    """
    for work, practitioner, teacher, manuscript, roll, chance, gain, outcome in page_rows(db, """
        SELECT work,practitioner,teacher,manuscript,roll,chance,observed_gain,outcome
        FROM technique_replications WHERE project=? ORDER BY work DESC
    """, (project,), page):
        source = f'teacher #{teacher}' if teacher is not None else (
            f'manuscript #{manuscript}' if manuscript is not None else 'personal knowledge')
        print(f'Work #{work} | practitioner #{practitioner} | {source} | {outcome or "scheduled"}')
        if roll is not None:
            print(f'  Roll {roll}/{chance} | mastery gain {gain}')
