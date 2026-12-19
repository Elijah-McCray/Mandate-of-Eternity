"""Institution-backed research teams that pair a lead with a working apprentice."""

from mandate_sim import research
from mandate_sim.runtime import reservations, scheduler
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get


SCHEMA = """
CREATE TABLE research_partnerships(
    project INTEGER PRIMARY KEY REFERENCES research_projects(id),
    institution INTEGER NOT NULL REFERENCES organizations(id),
    mentor INTEGER NOT NULL REFERENCES people(id),
    apprentice INTEGER NOT NULL REFERENCES people(id),
    apprenticeship INTEGER NOT NULL REFERENCES apprenticeships(student),
    focus TEXT NOT NULL,
    started INTEGER NOT NULL,
    ended INTEGER,
    result TEXT CHECK(result IN ('completed','interrupted')),
    CHECK(mentor<>apprentice),
    CHECK((ended IS NULL)=(result IS NULL))
);
CREATE INDEX active_research_partners ON research_partnerships(institution,started)
    WHERE ended IS NULL;
CREATE TABLE research_partnership_seasons(
    id INTEGER PRIMARY KEY,
    project INTEGER NOT NULL REFERENCES research_partnerships(project),
    year INTEGER NOT NULL,
    mentor INTEGER NOT NULL REFERENCES people(id),
    apprentice INTEGER NOT NULL REFERENCES people(id),
    sample_quality INTEGER NOT NULL CHECK(sample_quality BETWEEN 0 AND 100),
    outcome TEXT NOT NULL,
    UNIQUE(project,year)
);
CREATE INDEX research_partner_history ON research_partnership_seasons(apprentice,year DESC);
"""

HISTORY_SCHEMA = """
CREATE TABLE research_partnership_history(
    id INTEGER PRIMARY KEY,
    project INTEGER NOT NULL REFERENCES research_projects(id),
    institution INTEGER NOT NULL REFERENCES organizations(id),
    mentor INTEGER NOT NULL REFERENCES people(id),
    apprentice INTEGER NOT NULL REFERENCES people(id),
    apprenticeship INTEGER NOT NULL REFERENCES apprenticeships(student),
    focus TEXT NOT NULL,
    started INTEGER NOT NULL,
    ended INTEGER NOT NULL,
    result TEXT NOT NULL CHECK(result IN ('completed','interrupted'))
);
CREATE INDEX research_partnership_cycles ON research_partnership_history(project,started,id);
"""

FINANCE_SCHEMA = """
CREATE TABLE research_season_costs(
    project INTEGER NOT NULL REFERENCES research_projects(id),
    year INTEGER NOT NULL,
    institution INTEGER NOT NULL REFERENCES organizations(id),
    site INTEGER NOT NULL REFERENCES settlements(id),
    amount INTEGER NOT NULL CHECK(amount>=0),
    treasury_before INTEGER NOT NULL CHECK(treasury_before>=0),
    treasury_after INTEGER NOT NULL CHECK(treasury_after>=0),
    outcome TEXT NOT NULL CHECK(outcome IN ('funded','unfunded')),
    PRIMARY KEY(project,year),
    CHECK((outcome='funded' AND treasury_before-treasury_after=amount)
       OR (outcome='unfunded' AND amount>treasury_before AND treasury_before=treasury_after))
);
CREATE INDEX research_season_cost_history ON research_season_costs(site,year DESC,project);
"""


def assign(db, year):
    """Assign.

    Parameters: db, year.
    """
    projects = db.execute('''SELECT
        p.id,
        p.site,
        p.kind,
        p.target,
        p.title
    FROM research_projects p
        WHERE p.state='open' AND NOT EXISTS(SELECT 1 FROM research_partnerships x
            WHERE x.project=p.id AND x.ended IS NULL)
        ORDER BY p.opened,p.id''').fetchall()
    for project, site, kind, target, title in projects:
        mentors = db.execute('''SELECT m.person,p.comprehension,
                coalesce((SELECT max(v.score) FROM vocational_expertise v WHERE v.person=p.id),0)
            FROM research_members m JOIN people p ON p.id=m.person
            WHERE m.project=? AND m.departed IS NULL AND m.role IN ('lead','contributor')
              AND p.death IS NULL AND p.home=?
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS(SELECT 1 FROM secluded_studies d WHERE d.person=p.id AND d.ended IS NULL)
            ORDER BY (m.role='lead') DESC,p.comprehension DESC,p.id''',
                             (project, site)).fetchall()
        mentor = next((row for row in mentors if row[1] >= 45 and
                      reservations.available(db, row[0], 'research')), None)
        if mentor is None:
            continue
        institution = db.execute('''SELECT o.id FROM organizations o JOIN memberships m
            ON m.organization=o.id AND m.person=? AND m.kind=o.kind
            WHERE o.home=? AND o.dissolved IS NULL
            ORDER BY (o.kind='sect') DESC,(o.kind='guild') DESC,o.id LIMIT 1''',
                                 (mentor[0], site)).fetchone()
        if institution is None:
            continue
        candidates = db.execute('''SELECT a.student,
                coalesce((SELECT max(v.score) FROM vocational_expertise v WHERE v.person=p.id),0),
                p.comprehension
            FROM apprenticeships a JOIN people p ON p.id=a.student
            WHERE a.settlement=? AND a.ended IS NULL AND a.mentor=? AND p.death IS NULL AND p.home=?
              AND NOT EXISTS(SELECT 1 FROM away_residents x WHERE x.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS(SELECT 1 FROM secluded_studies d WHERE d.person=p.id AND d.ended IS NULL)
              AND NOT EXISTS(SELECT 1 FROM research_members m WHERE m.project=?
                  AND m.person=p.id AND m.departed IS NULL)
              AND NOT EXISTS(SELECT 1 FROM research_partnerships r
                  WHERE r.apprentice=p.id AND r.ended IS NULL)
            ORDER BY coalesce((SELECT max(v.score) FROM vocational_expertise v
                WHERE v.person=p.id),0),p.comprehension,p.id''',
                                (site, mentor[0], site, project)).fetchone()
        if candidates is None or not reservations.available(db, candidates[0], 'research'):
            continue
        apprentice, skill, comprehension = candidates
        focus = f'{kind} #{target}: {title}'
        db.execute('SAVEPOINT assign_research_partnership')
        if not research.join(db, project, apprentice, year, 'apprentice', 'guided by the project lead'):
            db.execute('ROLLBACK TO assign_research_partnership')
            db.execute('RELEASE assign_research_partnership')
            continue
        prior = db.execute('''SELECT
            institution,
            mentor,
            apprentice,
            apprenticeship,
            focus,
            started,
            ended,
            result
        FROM research_partnerships WHERE project=? AND ended IS NOT NULL''', (project,)).fetchone()
        if prior:
            db.execute('''INSERT INTO research_partnership_history
                (project,institution,mentor,apprentice,apprenticeship,focus,started,ended,result)
                VALUES(?,?,?,?,?,?,?,?,?)''', (project, *prior))
            db.execute('''UPDATE research_partnerships SET institution=?,mentor=?,apprentice=?,
                apprenticeship=?,focus=?,started=?,ended=NULL,result=NULL WHERE project=?''',
                       (institution[0], mentor[0], apprentice, apprentice, focus, year, project))
        else:
            db.execute('''INSERT INTO research_partnerships
                (project,institution,mentor,apprentice,apprenticeship,focus,started)
                VALUES(?,?,?,?,?,?,?)''',
                       (project, institution[0], mentor[0], apprentice, apprentice, focus, year))
        due = scheduler.year_tick(year + 1)
        if not all(reservations.acquire(db, person, 'research', 'research', project,
                                        f'research project #{project}', scheduler.year_tick(year), due)
                   for person in (mentor[0], apprentice)):
            db.execute('ROLLBACK TO assign_research_partnership')
            db.execute('RELEASE assign_research_partnership')
            continue
        db.execute('RELEASE assign_research_partnership')
        record(db, year, 'research_partnership_started', mentor[0],
               f'Institution #{institution[0]} paired mentor #{mentor[0]} and apprentice '
               f'#{apprentice} on research project #{project}')


def progress(db, year):
    """Progress.

    Parameters: db, year.
    """
    season_cost = get(db, 'research-season-cost')
    rows = db.execute('''SELECT p.project,p.institution,p.mentor,p.apprentice,p.apprenticeship,
            p.focus,r.site,r.state,o.dissolved,mentor.home,apprentice.home,
            mentor.death,apprentice.death,s.shortage,
            coalesce((SELECT max(v.score) FROM vocational_expertise v
                WHERE v.person=apprentice.id),0),mentor.comprehension,apprentice.comprehension,
            EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=mentor.id AND i.resolved IS NULL),
            EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=apprentice.id AND i.resolved IS NULL),
            EXISTS(SELECT 1 FROM away_residents a WHERE a.person=mentor.id),
            EXISTS(SELECT 1 FROM away_residents a WHERE a.person=apprentice.id)
        FROM research_partnerships p JOIN research_projects r ON r.id=p.project
        JOIN organizations o ON o.id=p.institution
        JOIN people mentor ON mentor.id=p.mentor JOIN people apprentice ON apprentice.id=p.apprentice
        JOIN settlements s ON s.id=r.site
        WHERE p.ended IS NULL AND p.started<? ORDER BY p.project''', (year,)).fetchall()
    for (project, institution, mentor, apprentice, apprenticeship, focus, site, state, dissolved,
         mentor_home, apprentice_home, mentor_death, apprentice_death, shortage,
         skill, mentor_comprehension, apprentice_comprehension, ill1, ill2, away1, away2) in rows:
        if state != 'open':
            _finish(db, year, project, 'completed' if state == 'completed' else 'interrupted')
            continue
        if db.execute('SELECT 1 FROM research_partnership_seasons WHERE project=? AND year=?',
                      (project, year)).fetchone():
            continue
        active = db.execute('''SELECT 1 FROM apprenticeships WHERE student=? AND mentor=?
            AND settlement=? AND ended IS NULL''', (apprentice, mentor, site)).fetchone()
        if (dissolved is not None or mentor_home != site or apprentice_home != site or
                mentor_death is not None or apprentice_death is not None or not active or away1 or away2):
            _finish(db, year, project, 'interrupted')
            continue
        if shortage or ill1 or ill2:
            _release(db, year, project, mentor, apprentice, 'research paused')
            db.execute('''INSERT OR IGNORE INTO research_partnership_seasons
                (project,year,mentor,apprentice,sample_quality,outcome) VALUES(?,?,?,?,0,?)''',
                       (project, year, mentor, apprentice, 'paused'))
            continue
        if not _hold(db, year, project, mentor, apprentice):
            db.execute('''INSERT OR IGNORE INTO research_partnership_seasons
                (project,year,mentor,apprentice,sample_quality,outcome) VALUES(?,?,?,?,0,?)''',
                       (project, year, mentor, apprentice, 'commitment unavailable'))
            continue
        funded = db.execute('''SELECT outcome FROM research_season_costs WHERE project=? AND year=?''',
                            (project, year)).fetchone()
        if funded is None:
            treasury = db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?',
                                  (site,)).fetchone()
            before = treasury[0] if treasury else 0
            paid = not season_cost or bool(db.execute('''UPDATE settlement_economy
                SET treasury=treasury-? WHERE settlement=? AND treasury>=?''',
                                                      (season_cost, site, season_cost)).rowcount)
            after = before - season_cost if paid else before
            outcome = 'funded' if paid else 'unfunded'
            db.execute('''INSERT INTO research_season_costs
                (project,year,institution,site,amount,treasury_before,treasury_after,outcome)
                VALUES(?,?,?,?,?,?,?,?)''',
                       (project, year, institution, site, season_cost, before, after, outcome))
        else:
            outcome = funded[0]
        if outcome != 'funded':
            _release(db, year, project, mentor, apprentice, 'research season lacked public funding')
            db.execute('''INSERT OR IGNORE INTO research_partnership_seasons
                (project,year,mentor,apprentice,sample_quality,outcome) VALUES(?,?,?,?,0,?)''',
                       (project, year, mentor, apprentice, 'unfunded'))
            continue
        quality = max(10, min(100, 32 + mentor_comprehension // 3 +
                      apprentice_comprehension // 8 + skill // 5))
        inserted = db.execute('''INSERT OR IGNORE INTO research_partnership_seasons
            (project,year,mentor,apprentice,sample_quality,outcome) VALUES(?,?,?,?,?,?)''',
                              (project, year, mentor, apprentice, quality, 'evidence'))
        if inserted.rowcount:
            season = inserted.lastrowid
            research.evidence(db, project, apprentice, 'guided sample', season, year,
                              f'Apprentice evaluated {focus}', quality)


def _finish(db, year, project, result):
    """Finish.

    Parameters: db, year, project, result.
    """
    db.execute('UPDATE research_partnerships SET ended=?,result=? WHERE project=? AND ended IS NULL',
               (year, result, project))
    mentor = db.execute('SELECT mentor FROM research_partnerships WHERE project=?',
                        (project,)).fetchone()[0]
    apprentice = db.execute(
        'SELECT apprentice FROM research_partnerships WHERE project=?', (project,)).fetchone()[0]
    _release(db, year, project, mentor, apprentice, result)
    record(db, year, 'research_partnership_' + result, mentor,
           f'Research partnership for project #{project} {result}')


def _release(db, year, project, mentor, apprentice, reason):
    """Release.

    Parameters: db, year, project, mentor, apprentice, reason.
    """
    tick = scheduler.year_tick(year)
    for person in (mentor, apprentice):
        reservations.release(db, person, 'research', 'research', project, tick, reason)


def _hold(db, year, project, mentor, apprentice):
    """Hold.

    Parameters: db, year, project, mentor, apprentice.
    """
    tick = scheduler.year_tick(year)
    due = scheduler.year_tick(year + 1)
    db.execute('SAVEPOINT hold_research_time')
    try:
        for person in (mentor, apprentice):
            active = db.execute('''SELECT 1 FROM practice_reservations
                WHERE person=? AND slot='research' AND owner_type='research' AND owner_id=? AND released IS NULL''',
                                (person, project)).fetchone()
            if active:
                reservations.revise(db, person, 'research', 'research', project, tick, due,
                                    'annual research season')
            elif not reservations.acquire(db, person, 'research', 'research', project,
                                          f'research project #{project}', tick, due):
                raise ValueError('Research time is already committed')
        db.execute('RELEASE hold_research_time')
        return True
    except ValueError:
        db.execute('ROLLBACK TO hold_research_time')
        db.execute('RELEASE hold_research_time')
        return False


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    progress(db, year)
    assign(db, year)


def inspect(db, project, page=1):
    """Inspect.

    Parameters: db, project, page.
    """
    if page < 1 or page > 1000000:
        raise ValueError('Invalid page')
    row = db.execute('''SELECT
        institution,
        mentor,
        apprentice,
        apprenticeship,
        focus,
        started,
        ended,
        result
    FROM research_partnerships WHERE project=?''', (project,)).fetchone()
    if row is None:
        print('No institution-backed team is recorded for that project.')
        return
    institution, mentor, apprentice, apprenticeship, focus, started, ended, result = row
    print(
        f'Project #{project} | institution #{institution} | mentor #{mentor} | apprentice #{apprentice}')
    print(f'Apprenticeship #{apprenticeship} | {focus} | started {started}' +
          (f' | {result} in {ended}' if ended is not None else ' | active'))
    for role, person in (('mentor', mentor), ('apprentice', apprentice)):
        reservation = db.execute('''SELECT due FROM practice_reservations
            WHERE person=? AND slot='research' AND owner_type='research' AND owner_id=? AND released IS NULL''',
                                 (person, project)).fetchone()
        if reservation:
            print(f'  {role} #{person} | research time reserved through tick {reservation[1]}')
        else:
            print(f'  {role} #{person} | no active research-time reservation')
    cycles = db.execute('''SELECT
        mentor,
        apprentice,
        focus,
        started,
        ended,
        result
    FROM research_partnership_history WHERE project=? ORDER BY started DESC,id DESC
        LIMIT 11 OFFSET ?''', (project, (page - 1) * 10)).fetchall()
    for old_mentor, old_apprentice, old_focus, old_started, old_ended, old_result in cycles[:10]:
        print(f'  Prior team #{old_mentor} / #{old_apprentice} | {old_focus} | '
              f'years {old_started}-{old_ended} | {old_result}')
    if len(cycles) > 10:
        print(f'More prior team cycles on page {page+1}.')
    rows = db.execute('''SELECT
        s.year,
        s.sample_quality,
        s.outcome,
        c.institution,
        c.amount,
        c.treasury_before,
        c.treasury_after
    FROM research_partnership_seasons s
        LEFT JOIN research_season_costs c ON c.project=s.project AND c.year=s.year
        WHERE s.project=? ORDER BY s.year DESC LIMIT 16 OFFSET ?''', (project, (page - 1) * 15)).fetchall()
    if not rows:
        print('No project seasons recorded yet.')
    for year, quality, outcome, sponsor, cost, before, after in rows[:15]:
        print(f'  Year {year} | {outcome} | sample quality {quality}')
        if sponsor is not None:
            print(f'    Funding from institution #{sponsor}: {cost} coins | '
                  f'treasury {before} to {after}')
    if len(rows) > 15:
        print(f'More research seasons on page {page+1}.')
