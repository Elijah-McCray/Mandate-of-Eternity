"""Alternative cultivation traditions with mentors and independent advancement."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE path_traditions(
    path TEXT PRIMARY KEY, founder INTEGER NOT NULL REFERENCES people(id),
    home INTEGER NOT NULL REFERENCES settlements(id), founded INTEGER NOT NULL
);
CREATE TABLE path_practitioners(
    person INTEGER PRIMARY KEY REFERENCES people(id), path TEXT NOT NULL REFERENCES path_traditions(path),
    mentor INTEGER REFERENCES people(id), joined INTEGER NOT NULL, stage INTEGER NOT NULL CHECK(stage BETWEEN 0 AND 4),
    practice INTEGER NOT NULL CHECK(practice>=0), last_practice INTEGER NOT NULL
);
CREATE INDEX practitioners_by_path ON path_practitioners(path,stage,person);
CREATE TABLE path_advances(
    person INTEGER NOT NULL REFERENCES path_practitioners(person), stage INTEGER NOT NULL,
    year INTEGER NOT NULL, lifespan_gain INTEGER NOT NULL, PRIMARY KEY(person,stage)
);
"""


@dataclass(frozen=True)
class Path:
    """Path data and behavior."""
    title: str
    attribute: str
    founder_minimum: int
    trainee_minimum: int
    qi: int
    lifespan: int
    stages: tuple


PATHS = (
    Path('Body Tempering', 'strength', 97, 72, 38, 11,
         ('Student', 'Hardened Frame', 'Iron Breath', 'Living Pillar', 'Diamond Vessel')),
    Path('Still Mind', 'comprehension', 97, 75, 54, 16,
         ('Listener', 'Held Thought', 'Clear Mind', 'Quiet Horizon', 'Empty Mirror')),
    Path('Vital Weaving', 'loyalty', 95, 69, 62, 19,
         ('Attuned', 'Steady Pulse', 'Woven Vitality', 'Silver Circulation', 'Radiant Heart')),
)


def founders(world, year):
    """Founders.

    Parameters: world, year.
    """
    if year < 9:
        return
    db = world.db
    seed = int(world.meta('seed')) % 121373
    known = {name for (name,) in db.execute('SELECT path FROM path_traditions')}
    for descriptor in PATHS:
        if descriptor.title in known:
            continue
        # The attribute identifier is fixed by the Path catalog.
        query = f'''SELECT p.id,p.home FROM people p JOIN settlements s ON s.id=p.home
            WHERE p.death IS NULL AND p.root=0 AND p.{descriptor.attribute}>=?
              AND ?-p.birth BETWEEN 22 AND 58 AND s.qi>=? AND s.shortage=0
              AND (p.id*137+?*9389+?)%131=0
              AND (p.comprehension>=70 OR p.physique>0 OR p.bone>0)
              AND NOT EXISTS (SELECT 1 FROM path_practitioners q WHERE q.person=p.id)
            ORDER BY p.{descriptor.attribute} DESC,p.comprehension DESC,p.id LIMIT 1'''
        elected = db.execute(query, (descriptor.founder_minimum, year,
                             descriptor.qi, year, seed)).fetchone()
        if elected:
            person, home = elected
            db.execute('INSERT INTO path_traditions VALUES(?,?,?,?)',
                       (descriptor.title, person, home, year))
            db.execute('INSERT INTO path_practitioners VALUES(?,?,NULL,?,1,0,?)',
                       (person, descriptor.title, year, year))
            record(db, year, 'alternative_path_founded', person,
                   f'Founded {descriptor.title} in settlement #{home}')


def acquire(db, year, seed):
    """Acquire.

    Parameters: db, year, seed.
    """
    for descriptor in PATHS:
        mentors = db.execute('''SELECT q.person,p.home,q.stage,row_number() OVER (
                PARTITION BY p.home ORDER BY q.stage DESC,p.comprehension DESC,p.id
            ) priority
            FROM path_practitioners q JOIN people p ON p.id=q.person
            WHERE q.path=? AND q.stage>=1 AND p.death IS NULL
              AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
            ORDER BY p.home,priority''', (descriptor.title,)).fetchall()
        for mentor, home, stage, priority in mentors:
            if priority > 3 or (mentor + year) % 3:
                continue
            learner = db.execute(f'''SELECT p.id FROM people p JOIN settlements s ON s.id=p.home
                WHERE p.home=? AND p.death IS NULL AND p.root=0 AND ?-p.birth BETWEEN 14 AND 60
                AND p.{descriptor.attribute}>=? AND s.shortage=0
                AND NOT EXISTS (SELECT 1 FROM path_practitioners q WHERE q.person=p.id)
                AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
                ORDER BY (p.id*127763+?*2591+?)%100003,p.id LIMIT 1''',
                                 (home, year, descriptor.trainee_minimum, year, seed)).fetchone()
            if learner:
                db.execute('INSERT INTO path_practitioners VALUES(?,?,?, ?,0,?,?)',
                           (learner[0], descriptor.title, mentor, year, stage, year))
                record(db, year, 'alternative_path_learned',
                       learner[0], f'Learned {descriptor.title} from #{mentor}')


def practice(db, year):
    """Practice.

    Parameters: db, year.
    """
    for descriptor in PATHS:
        db.execute(f'''UPDATE path_practitioners AS q SET
            practice=practice+max(1,2+p.{descriptor.attribute}/12+s.qi/25+2*p.physique
              +4*EXISTS (SELECT 1 FROM people mentor WHERE mentor.id=q.mentor
                  AND mentor.home=p.home AND mentor.death IS NULL) - CASE WHEN s.shortage>0 THEN 6 ELSE 0 END),
            last_practice=?
            FROM people p JOIN settlements s ON s.id=p.home
            WHERE q.person=p.id AND q.path=? AND q.stage<4 AND p.death IS NULL AND ?-p.birth>=14
              AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)''',
                   (year, descriptor.title, year))
        advances = db.execute('''UPDATE path_practitioners SET stage=stage+1,practice=practice-(75+stage*45)
            WHERE path=? AND stage<4 AND last_practice=? AND practice>=75+stage*45
            RETURNING person,stage''', (descriptor.title, year)).fetchall()
        for person, stage in advances:
            gain = descriptor.lifespan * stage
            db.execute('UPDATE people SET lifespan=lifespan+? WHERE id=?', (gain, person))
            db.execute('INSERT INTO path_advances VALUES(?,?,?,?)', (person, stage, year, gain))
            record(db, year, 'path_advanced', person,
                   f'Advanced to {descriptor.stages[stage]} on {descriptor.title} (+{gain} lifespan)')
        if advances:
            from mandate_sim.runtime import scheduler
            scheduler.reconcile_natural_deaths(db, scheduler.year_tick(year))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    founders(world, year)
    acquire(world.db, year, int(world.meta('seed')) % 100003)
    practice(world.db, year)


def inspect_person(db, pid):
    """Inspect person.

    Parameters: db, pid.
    """
    row = db.execute(
        'SELECT path,mentor,joined,stage,practice FROM path_practitioners WHERE person=?', (pid,)).fetchone()
    if row:
        name, mentor, joined, stage, amount = row
        descriptor = next(path for path in PATHS if path.title == name)
        print(f'{name} | {descriptor.stages[stage]} | practice {amount} | joined {joined}' +
              (f' | mentor #{mentor}' if mentor else ''))


def inspect(db, name=None):
    """Inspect.

    Parameters: db, name.
    """
    for name, founder, home, year, living, stage in db.execute('''SELECT t.path,t.founder,t.home,t.founded,
        sum(CASE WHEN p.death IS NULL THEN 1 ELSE 0 END),max(q.stage)
        FROM path_traditions t JOIN path_practitioners q ON q.path=t.path JOIN people p ON p.id=q.person
        WHERE (? IS NULL OR lower(t.path)=lower(?))
        GROUP BY t.path ORDER BY t.founded,t.path''', (name, name)):
        descriptor = next(path for path in PATHS if path.title == name)
        print(f'{name} | founded by #{founder} in settlement #{home} in year {year} | {living} living practitioners '
              f'| highest stage {descriptor.stages[stage]}')
