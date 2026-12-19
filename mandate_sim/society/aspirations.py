"""Persistent personal ambitions that inform annual tactical planning."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for, traits


SCHEMA = """
CREATE TABLE aspirations(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id), goal TEXT NOT NULL,
    chosen INTEGER NOT NULL, reviewed INTEGER NOT NULL, deadline INTEGER NOT NULL,
    drive INTEGER NOT NULL CHECK(drive BETWEEN 0 AND 100),
    progress INTEGER NOT NULL CHECK(progress BETWEEN 0 AND 100),
    resolved INTEGER, outcome TEXT CHECK(outcome IN ('achieved','abandoned','interrupted')),
    CHECK((resolved IS NULL AND outcome IS NULL) OR (resolved IS NOT NULL AND outcome IS NOT NULL))
);
CREATE UNIQUE INDEX current_aspiration ON aspirations(person) WHERE resolved IS NULL;
CREATE INDEX aspiration_reviews ON aspirations(reviewed,id) WHERE resolved IS NULL;
CREATE INDEX aspiration_history_by_person ON aspirations(person,chosen,id);
CREATE TABLE aspiration_milestones(
    aspiration INTEGER NOT NULL REFERENCES aspirations(id), year INTEGER NOT NULL,
    progress INTEGER NOT NULL CHECK(progress BETWEEN 0 AND 100), detail TEXT NOT NULL,
    PRIMARY KEY(aspiration,year)
);
CREATE INDEX techniques_by_founder ON techniques(founder,year);
CREATE INDEX manuscripts_by_author ON manuscripts(author,written);
CREATE INDEX council_terms_by_leader ON council_terms(leader,began);
CREATE INDEX organizations_by_leader ON organizations(leader) WHERE dissolved IS NULL;
CREATE INDEX apprenticeships_by_mentor ON apprenticeships(mentor,ended) WHERE result='qualified';
CREATE INDEX schools_by_head ON schools(head);
CREATE INDEX school_exams_by_school ON school_exams(school,year);
CREATE INDEX journey_history_by_person ON study_journeys(person,began);
"""


@dataclass(frozen=True)
class Ambition:
    """Ambition data and behavior."""
    name: str
    lifespan: int
    social_goal: str
    preferred_plan: str


CATALOG = {
    goal.name: goal for goal in (
        Ambition('create a technique', 18, 'seek_knowledge', 'research'),
        Ambition('preserve a method', 24, 'seek_knowledge', 'preserve'),
        Ambition('lead a community', 33, 'seek_status', 'seek_affiliation'),
        Ambition('educate a successor', 28, 'build_relationships', 'livelihood'),
        Ambition('support a household', 29, 'preserve_family', 'livelihood'),
        Ambition('master a technique', 25, 'cultivate', 'practice'),
        Ambition('learn in another town', 23, 'seek_knowledge', 'apprentice'),
    )
}


def choose(db, year, seed):
    """Choose.

    Parameters: db, year, seed.
    """
    candidates = db.execute('''SELECT
        p.id,
        p.root,
        p.physique,
        p.ambition,
        p.loyalty,
        p.comprehension,
        f.profession
    FROM people p JOIN professions f ON f.person=p.id
        WHERE p.death IS NULL AND p.birth<=?-18 AND p.birth>=?-55 AND p.ambition+p.loyalty>=100
          AND (p.id*7993+?)%85=0 AND NOT EXISTS (SELECT 1 FROM aspirations a
              WHERE a.person=p.id AND (a.resolved IS NULL OR a.resolved>=?-5))
        ORDER BY p.id''', (year, year, year * 191 + seed % 100003, year)).fetchall()
    for pid, root, physique, ambition, loyalty, comprehension, trade in candidates:
        personality = traits(seed, pid, ambition, loyalty)
        options = [
            (personality['family_devotion'] + loyalty // 3, 'support a household'),
            (ambition + personality['honor'] // 5, 'lead a community'),
            (personality['kindness'] + comprehension // 3 + (12 if trade in ('scribe', 'healer') else 0),
             'educate a successor'),
        ]
        if root or physique:
            options.extend((
                (comprehension + personality['curiosity'] // 2, 'create a technique'),
                (loyalty + personality['discipline'] // 3, 'preserve a method'),
                (ambition + personality['discipline'] // 2, 'master a technique'),
                (personality['curiosity'] + personality['courage'] // 3, 'learn in another town'),
            ))
        rng = rng_for(seed, 'aspiration', pid, year)
        motive, name = max(options, key=lambda item: item[0] + rng.randrange(-13, 14))
        drive = min(98, max(35, motive * 3 // 4))
        task = CATALOG[name]
        identity = db.execute('''INSERT INTO aspirations(person,goal,chosen,reviewed,deadline,drive,progress)
            VALUES(?,?,?,?,?,?,0)''', (pid, name, year, year, year + task.lifespan, drive)).lastrowid
        record(db, year, 'aspiration_chosen', pid, f'Chose to {name} (aspiration #{identity})')


def scalar(db, sql, args):
    """Scalar.

    Parameters: db, sql, args.
    """
    return db.execute(sql, args).fetchone()[0]


def measure(db, pid, name, chosen):
    """Measure.

    Parameters: db, pid, name, chosen.
    """
    if name == 'create a technique':
        made = scalar(db, 'SELECT count(*) FROM techniques WHERE founder=? AND year>=?', (pid, chosen))
        study = scalar(db, 'SELECT coalesce(max(mastery),0) FROM knowledge WHERE person=?', (pid,))
        return (100 if made else min(80, study)), f'{made} techniques invented'
    if name == 'preserve a method':
        copies = scalar(
            db, 'SELECT count(*) FROM manuscripts WHERE author=? AND written>=?', (pid, chosen))
        library = scalar(
            db, 'SELECT count(*) FROM knowledge WHERE person=? AND mastery>=38', (pid,))
        return min(100, copies * 100 + library * 20), f'{copies} manuscript copies'
    if name == 'lead a community':
        led = scalar(db, '''SELECT EXISTS(SELECT 1 FROM council_terms WHERE leader=? AND began>=?)
            OR EXISTS(SELECT 1 FROM organizations WHERE leader=? AND dissolved IS NULL)
            OR EXISTS(SELECT 1 FROM guilds WHERE leader=? AND closed IS NULL)''', (pid, chosen, pid, pid))
        membership = scalar(db, 'SELECT count(*) FROM memberships WHERE person=?', (pid,))
        return (100 if led else min(70, membership * 25)), 'Current or recent leadership' if led else 'Participates in institutions'
    if name == 'educate a successor':
        apprentices = scalar(db, '''SELECT count(*) FROM apprenticeships WHERE mentor=? AND ended>=?
            AND result='qualified' ''', (pid, chosen))
        students = scalar(db, '''SELECT count(*) FROM school_exams e JOIN schools s ON s.id=e.school
            WHERE s.head=? AND e.year>=? AND e.distinction=1''', (pid, chosen))
        disciples = scalar(db, '''SELECT count(*) FROM discipleships WHERE mentor=? AND ended>=?
            AND result='graduated' ''', (pid, chosen))
        return min(100, apprentices * 50 + students * 30 + disciples * 65), (
            f'{apprentices} qualified apprentices, {students} distinctions, {disciples} graduated disciples')
    if name == 'support a household':
        row = db.execute('''SELECT h.savings,count(child.person) FROM household_members m
            JOIN households h ON h.id=m.household LEFT JOIN household_members child
                ON child.household=h.id AND child.role='child' AND child.departed IS NULL
            WHERE m.person=? AND m.departed IS NULL GROUP BY h.id''', (pid,)).fetchone()
        savings, residents = row if row else (0, 0)
        return min(100, savings + residents * 15), f'{savings} household savings and {residents} children'
    if name == 'master a technique':
        mastery = scalar(
            db, 'SELECT coalesce(max(mastery),0) FROM knowledge WHERE person=?', (pid,))
        return min(100, mastery * 100 // 90), f'Highest mastery {mastery}'
    learned = scalar(db, '''SELECT count(*) FROM study_journeys WHERE person=? AND began>=?
        AND knowledge IS NOT NULL''', (pid, chosen))
    traveling = scalar(db, '''SELECT count(*) FROM study_journeys WHERE person=? AND began>=?
        AND ended IS NULL''', (pid, chosen))
    return (100 if learned else 40 if traveling else 0), 'Distant instruction' if learned else 'Looking for instruction'


def review(db, year):
    """Review.

    Parameters: db, year.
    """
    due = db.execute('''SELECT
        a.id,
        a.person,
        a.goal,
        a.chosen,
        a.deadline,
        a.drive,
        a.progress,
        p.death,
        s.shortage
    FROM aspirations a JOIN people p ON p.id=a.person LEFT JOIN settlements s ON s.id=p.home
        WHERE a.resolved IS NULL AND (a.reviewed<=? OR p.death=?) ORDER BY a.id''', (year - 3, year)).fetchall()
    for identity, pid, name, chosen, deadline, drive, previous, death, shortage in due:
        progress, detail = measure(db, pid, name, chosen)
        updated = min(100, max(0, drive + (3 if progress > previous else -5 if shortage else -2)))
        outcome = 'interrupted' if death is not None else 'achieved' if progress >= 100 else (
            'abandoned' if year >= deadline or updated < 12 else None)
        if progress != previous or outcome is not None:
            db.execute('INSERT INTO aspiration_milestones VALUES(?,?,?,?)',
                       (identity, year, progress, detail))
        db.execute('UPDATE aspirations SET reviewed=?,drive=?,progress=?,resolved=?,outcome=? WHERE id=?',
                   (year, updated, progress, year if outcome else None, outcome, identity))
        if outcome:
            record(db, year, 'aspiration_' + outcome, pid,
                   f'Aspiration #{identity} to {name} was {outcome}')
            if outcome == 'achieved':
                db.execute('UPDATE npc_state SET reputation=min(100,reputation+2) WHERE person=?', (pid,))


def current(db, pid):
    """Current.

    Parameters: db, pid.
    """
    row = db.execute(
        'SELECT goal,drive FROM aspirations WHERE person=? AND resolved IS NULL', (pid,)).fetchone()
    return (CATALOG[row[0]], row[1]) if row else (None, 0)


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    review(world.db, year)
    choose(world.db, year, int(world.meta('seed')))


def inspect(db, pid):
    """Inspect.

    Parameters: db, pid.
    """
    for identity, name, year, deadline, drive, progress, outcome in db.execute('''SELECT
        id,
        goal,
        chosen,
        deadline,
        drive,
        progress,
        outcome
    FROM aspirations WHERE person=? ORDER BY chosen DESC,id DESC LIMIT 10''', (pid,)):
        print(f'#{identity} | {name} | began {year} | review horizon {deadline} | motivation {drive} '
              f'| progress {progress}% | {outcome or "ongoing"}')
        for when, point, detail in db.execute('''SELECT
            year,
            progress,
            detail
        FROM aspiration_milestones
            WHERE aspiration=? ORDER BY year DESC LIMIT 8''', (identity,)):
            print(f'  Year {when} | {point}% | {detail}')
