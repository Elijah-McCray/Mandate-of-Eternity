"""Multi-season sect research with material costs, interruptions, and lineage."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.cultivation import PERSON_FIELDS, invent
from mandate_sim.institutions.sect_finance import post
from mandate_sim.society.society import rng_for
from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import labor_capacity
from mandate_sim.cultivation import manuscript_writing, technique_forms
from mandate_sim.runtime import tasks


SCHEMA = """
CREATE TABLE sect_research_projects(
    id INTEGER PRIMARY KEY, sect INTEGER NOT NULL REFERENCES organizations(id),
    scholar INTEGER NOT NULL REFERENCES people(id), parent INTEGER NOT NULL REFERENCES techniques(id),
    opened INTEGER NOT NULL, deadline INTEGER NOT NULL,
    progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
    ended INTEGER, outcome TEXT CHECK(outcome IN ('completed','expired','interrupted')),
    result INTEGER REFERENCES techniques(id),
    CHECK(deadline>opened),
    CHECK((outcome IS NULL)=(ended IS NULL)),
    CHECK((outcome IS 'completed')=(result IS NOT NULL))
);
CREATE UNIQUE INDEX active_sect_study ON sect_research_projects(sect) WHERE ended IS NULL;
CREATE UNIQUE INDEX active_scholar_study ON sect_research_projects(scholar) WHERE ended IS NULL;
CREATE INDEX sect_study_history ON sect_research_projects(sect,opened DESC);
CREATE TABLE sect_research_years(
    project INTEGER NOT NULL REFERENCES sect_research_projects(id), year INTEGER NOT NULL,
    gain INTEGER NOT NULL CHECK(gain>=0), funds INTEGER NOT NULL CHECK(funds>=0),
    paper INTEGER NOT NULL CHECK(paper>=0), status TEXT NOT NULL,
    PRIMARY KEY(project,year)
);
"""


def open_projects(db, year):
    """Open projects.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        o.id,
        o.leader,
        o.home
    FROM organizations o
        JOIN sect_charters c ON c.organization=o.id JOIN sect_endowments e ON e.sect=o.id
        JOIN settlements s ON s.id=o.home
        WHERE o.kind='sect' AND o.dissolved IS NULL AND c.doctrine IN ('archives','expeditions')
          AND s.shortage=0 AND e.balance>=25 AND (o.id+?)%4=0
          AND NOT EXISTS (SELECT 1 FROM sect_research_projects r WHERE r.sect=o.id
              AND (r.ended IS NULL OR r.ended>=?-4))
        ORDER BY o.id''', (year, year)).fetchall()
    for sect, leader, home in rows:
        selection = db.execute('''SELECT
            p.id,
            k.technique
        FROM memberships m JOIN people p ON p.id=m.person
            JOIN knowledge k ON k.person=p.id JOIN techniques t ON t.id=k.technique
            WHERE m.organization=? AND p.home=? AND p.death IS NULL AND p.realm>=1
              AND p.comprehension>=65 AND k.mastery>=60 AND t.lost_year IS NULL
              AND NOT EXISTS (SELECT 1 FROM sect_research_projects r WHERE r.scholar=p.id AND r.ended IS NULL)
              AND NOT EXISTS (SELECT 1 FROM sect_research_projects r WHERE r.sect=m.organization
                  AND r.parent=k.technique AND r.outcome='completed' AND r.ended>=?-18)
              AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
            ORDER BY p.comprehension+k.mastery DESC,p.ambition DESC,p.id,k.technique LIMIT 1''',
                               (sect, home, year)).fetchone()
        if selection is None:
            continue
        scholar, parent = selection
        identity = db.execute('''INSERT INTO sect_research_projects(sect,scholar,parent,opened,deadline)
            VALUES(?,?,?,?,?)''', (sect, scholar, parent, year, year + 7)).lastrowid
        record(db, year, 'sect_research_opened', leader,
               f'Sect #{sect} commissioned scholar #{scholar} to revise technique #{parent} in project #{identity}')


def finish(db, year, identity, scholar, outcome, result=None):
    """Finish.

    Parameters: db, year, identity, scholar, outcome, result.
    """
    db.execute('UPDATE sect_research_projects SET ended=?,outcome=?,result=? WHERE id=?',
               (year, outcome, result, identity))
    message = f'Sect research #{identity} {outcome}'
    if result is not None:
        message += f' with technique #{result}'
    return record(db, year, 'sect_research_' + outcome, scholar, message)


def season(db, identity, year, status, gain=0, funds=0, paper=0):
    """Season.

    Parameters: db, identity, year, status, gain, funds, paper.
    """
    db.execute('INSERT INTO sect_research_years VALUES(?,?,?,?,?,?)',
               (identity, year, gain, funds, paper, status))


def fund_season(db, sect, year, home, scholar, fee):
    """Fund season.

    Parameters: db, sect, year, home, scholar, fee.
    """
    balance = db.execute('SELECT balance FROM sect_endowments WHERE sect=?', (sect,)).fetchone()
    if balance is None or balance[0] < fee + 5:
        return 'unfunded'
    if not adjust(db, home, 'paper', -1):
        return 'no paper'
    if not post(db, sect, year, 'research_materials', -fee, scholar):
        raise RuntimeError(f'Sect #{sect} could not pay for research')
    return None


def progress(world, year):
    """Progress.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    rows = db.execute(f'''SELECT {PERSON_FIELDS},r.id,r.sect,r.parent,r.deadline,r.progress,
        o.home,o.dissolved,p.death,s.shortage,coalesce(k.mastery,0),t.difficulty,
        EXISTS (SELECT 1 FROM memberships m WHERE m.person=p.id AND m.organization=o.id),
        EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id),
        EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        FROM sect_research_projects r JOIN organizations o ON o.id=r.sect
        JOIN people p ON p.id=r.scholar JOIN techniques t ON t.id=r.parent
        JOIN settlements s ON s.id=o.home LEFT JOIN knowledge k ON k.person=p.id AND k.technique=t.id
        WHERE r.ended IS NULL AND r.opened<? AND NOT EXISTS (
            SELECT 1 FROM sect_research_years q WHERE q.project=r.id AND q.year=?)
        ORDER BY r.id''', (year, year)).fetchall()
    for (*person, identity, sect, parent, deadline, state, home, dissolved, death, shortage, mastery, difficulty,
         member, away, ill) in rows:
        scholar, residence = person[:2]
        if dissolved is not None or death is not None or not member or residence != home or mastery < 45:
            finish(db, year, identity, scholar, 'interrupted')
        elif year > deadline:
            finish(db, year, identity, scholar, 'expired')
        elif shortage or away or ill:
            season(db, identity, year, 'shortage' if shortage else 'scholar unavailable')
        else:
            if tasks.obstacle(db, scholar, home) or not labor_capacity.service_slots(
                    db, year, [scholar], 'research analysis', 8):
                season(db, identity, year, 'scholar time unavailable')
                continue
            fee = 3 + difficulty // 24
            interruption = fund_season(db, sect, year, home, scholar, fee)
            if interruption is not None:
                season(db, identity, year, interruption)
                continue
            labor_capacity.record_service(
                db, year, scholar, 'research analysis', 'sect research season', identity)
            rng = rng_for(seed, 'sect-research', identity, year)
            gain = min(100 - state, max(8, 8 +
                       (person[7] + mastery - difficulty) // 7 + rng.randint(-4, 4)))
            db.execute('UPDATE sect_research_projects SET progress=progress+? WHERE id=?',
                       (gain, identity))
            season(db, identity, year, 'studied', gain, fee, 1)
            if state + gain == 100:
                result = invent(db, year, person, parent, rng)
                form = db.execute('SELECT affinity,power,difficulty FROM techniques WHERE id=?',
                                  (result,)).fetchone()
                technique_forms.build(db, year, seed, result, parent, *form)
                manuscript = db.execute('''INSERT INTO manuscripts(technique,organization,author,written,expires)
                    VALUES(?,?,?,?,?)''', (result, sect, scholar, year, year + 20)).lastrowid
                event = finish(db, year, identity, scholar, 'completed', result)
                manuscript_writing.preserve_edition(db, manuscript, 'sect research', event)


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    progress(world, year)
    open_projects(world.db, year)


def inspect(db, sect):
    """Inspect.

    Parameters: db, sect.
    """
    for identity, scholar, parent, opened, deadline, progress, outcome, result in db.execute('''SELECT
        id,
        scholar,
        parent,
        opened,
        deadline,
        progress,
        outcome,
        result
    FROM sect_research_projects
        WHERE sect=? ORDER BY opened DESC,id DESC LIMIT 20''', (sect,)):
        status = outcome or f'{progress}% complete, deadline {deadline}'
        if result is not None:
            status += f' as technique #{result}'
        print(
            f'Project #{identity} | opened {opened} | scholar #{scholar} | parent #{parent} | {status}')
        for year, comment, gain, funds in db.execute('''SELECT
            year,
            status,
            gain,
            funds
        FROM sect_research_years
            WHERE project=? ORDER BY year DESC LIMIT 4''', (identity,)):
            print(f'  Year {year} | {comment} | +{gain} progress | {funds} funds')
