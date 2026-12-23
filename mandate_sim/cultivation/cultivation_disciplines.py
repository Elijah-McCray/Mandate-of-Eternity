"""Multi-year cultivation regimens with individual goals and tradeoffs."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.runtime import reservations, scheduler
from mandate_sim.cultivation import ambient


SCHEMA = """
CREATE TABLE cultivation_regimens(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id), approach TEXT NOT NULL,
    opened INTEGER NOT NULL, due INTEGER NOT NULL, technique INTEGER REFERENCES techniques(id),
    home INTEGER NOT NULL REFERENCES settlements(id), years_practiced INTEGER NOT NULL DEFAULT 0,
    ended INTEGER, result TEXT CHECK(result IN ('completed','interrupted','abandoned'))
);
CREATE UNIQUE INDEX current_regimen_by_person ON cultivation_regimens(person) WHERE ended IS NULL;
CREATE INDEX regimen_person_history ON cultivation_regimens(person,opened DESC);
CREATE TABLE regimen_practice(
    regimen INTEGER NOT NULL REFERENCES cultivation_regimens(id), year INTEGER NOT NULL,
    effect INTEGER NOT NULL, strain INTEGER NOT NULL, note TEXT NOT NULL, PRIMARY KEY(regimen,year)
);
"""


@dataclass(frozen=True)
class Approach:
    """Approach data and behavior."""
    name: str
    duration: int
    minimum_realm: int
    progress: int
    strain: int


APPROACHES = (
    Approach('patient circulation', 3, 1, 5, -5),
    Approach('focused breakthrough', 4, 2, 12, 6),
    Approach('method refinement', 4, 1, 2, 0),
    Approach('quiet restoration', 3, 1, 1, -12),
)
CATALOG = {item.name: item for item in APPROACHES}


def close(db, identity, person, year, name, result):
    """Close.

    Parameters: db, identity, person, year, name, result.
    """
    db.execute('UPDATE cultivation_regimens SET ended=?,result=? WHERE id=?', (year, result, identity))
    reservations.release(db, person, 'inner practice', 'regimen', identity,
                         scheduler.year_tick(year), result)
    record(db, year, 'regimen_' + result, person, f'Regimen #{identity}, {name}: {result}')


def practice(world, year):
    """Practice.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    active = db.execute('''SELECT r.id,r.person,r.approach,r.due,r.technique,r.home,r.years_practiced,
        p.home,p.death,p.realm,p.aptitude,p.comprehension,s.qi,s.shortage,
        coalesce(f.strain,0),EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id),
        EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL),p.root
        FROM cultivation_regimens r JOIN people p ON p.id=r.person JOIN settlements s ON s.id=r.home
        LEFT JOIN cultivation_foundations f ON f.person=p.id
        WHERE r.ended IS NULL ORDER BY r.id''').fetchall()
    for row in active:
        identity, pid, name, due, technique, home, practiced, location, death, realm, aptitude, learning, qi, shortage, strain, away, ill, root = row
        if death is not None or home != location:
            close(db, identity, pid, year, name, 'interrupted')
            continue
        if away or ill or shortage > 0:
            db.execute('INSERT INTO regimen_practice VALUES(?,?,0,0,?)',
                       (identity, year, 'travel' if away else 'illness' if ill else 'shortage'))
            if year >= due:
                close(db, identity, pid, year, name, 'abandoned')
            continue
        approach = CATALOG[name]
        if technique is not None and name == 'method refinement' and not db.execute(
                'SELECT 1 FROM knowledge WHERE person=? AND technique=?', (pid, technique)).fetchone():
            close(db, identity, pid, year, name, 'interrupted')
            continue
        request = 1 + approach.progress // 3
        received = ambient.draw(db, year, home, pid, root, 'regimen', str(identity), request)
        if not received and name != 'quiet restoration':
            db.execute("INSERT INTO regimen_practice VALUES(?,?,0,0,'field exhausted')", (identity, year))
            if year >= due:
                close(db, identity, pid, year, name, 'abandoned')
            continue
        rng = rng_for(seed, 'regimen-practice', identity, pid, year)
        gain = max(0, approach.progress + qi // 20 + aptitude // 30 + rng.randint(-2, 3))
        gain = gain * received // request
        if realm >= 10:
            gain = 0
        stress = approach.strain
        if name == 'focused breakthrough' and strain >= 45:
            gain //= 2
            stress += 3
        if gain:
            db.execute('UPDATE people SET progress=progress+? WHERE id=?', (gain, pid))
        if stress:
            if stress > 0:
                baseline = min(93, 20 + aptitude // 4 + learning // 5)
                db.execute(
                    'INSERT OR IGNORE INTO cultivation_foundations(person,quality) VALUES(?,?)', (pid, baseline))
            db.execute(
                'UPDATE cultivation_foundations SET strain=min(100,max(0,strain+?)) WHERE person=?', (stress, pid))
        if name == 'method refinement' and technique is not None:
            form = db.execute(
                'SELECT coherence FROM technique_forms WHERE technique=?', (technique,)).fetchone()
            db.execute('UPDATE knowledge SET mastery=min(100,mastery+?) WHERE person=? AND technique=?',
                       (3 + learning // 20 + (form[0] // 30 if form else 0), pid, technique))
        db.execute('INSERT INTO regimen_practice VALUES(?,?,?,?,?)',
                   (identity, year, gain, stress, f'practice with {received}/{request} ambient qi'))
        db.execute(
            'UPDATE cultivation_regimens SET years_practiced=years_practiced+1 WHERE id=?', (identity,))
        if year >= due:
            finished = practiced + 1 >= approach.duration - 1
            if finished and name in ('patient circulation', 'quiet restoration'):
                db.execute(
                    'UPDATE cultivation_foundations SET quality=min(100,quality+2) WHERE person=?', (pid,))
            close(db, identity, pid, year, name, 'completed' if finished else 'abandoned')


def choose(name, realm, ambition, loyalty, strain, technique, mastery):
    """Choose.

    Parameters: name, realm, ambition, loyalty, strain, technique, mastery.
    """
    if strain >= 26:
        return CATALOG['quiet restoration']
    if realm >= 2 and ambition >= 78:
        return CATALOG['focused breakthrough']
    if technique is not None and mastery < 88 and (loyalty >= 55 or name == 'preserve'):
        return CATALOG['method refinement']
    return CATALOG['patient circulation']


def enroll(world, year):
    """Enroll.

    Parameters: world, year.
    """
    if year < 9:
        return
    db = world.db
    candidates = db.execute('''SELECT p.id,p.home,p.realm,p.ambition,p.loyalty,coalesce(f.strain,0),
        k.technique,coalesce(k.mastery,0),r.goal
        FROM plans r JOIN people p ON p.id=r.person JOIN settlements s ON s.id=p.home
        LEFT JOIN cultivation_foundations f ON f.person=p.id
        LEFT JOIN knowledge k ON k.person=p.id AND k.technique=(
            SELECT q.technique FROM knowledge q WHERE q.person=p.id ORDER BY q.mastery DESC,q.technique LIMIT 1)
        WHERE p.death IS NULL AND p.realm BETWEEN 1 AND 3 AND p.birth<=?-18 AND s.shortage=0
          AND r.goal IN ('practice','preserve','research') AND (p.id+?)%4=0
          AND NOT EXISTS(SELECT 1 FROM path_seals z WHERE z.person=p.id AND z.ended IS NULL)
          AND NOT EXISTS (SELECT 1 FROM work_orders w WHERE w.actor=p.id
              AND w.slot='inner practice' AND w.status='active')
          AND NOT EXISTS (SELECT 1 FROM cultivation_regimens x WHERE x.person=p.id AND
              (x.ended IS NULL OR x.ended>=?-5))
          AND NOT EXISTS (SELECT 1 FROM secluded_studies d WHERE d.person=p.id AND d.ended IS NULL)
        ORDER BY p.home,p.realm DESC,p.id''', (year, year, year)).fetchall()
    used = set()
    for pid, home, realm, ambition, loyalty, strain, technique, mastery, goal in candidates:
        if home in used:
            continue
        if not reservations.available(db, pid, 'inner practice'):
            continue
        approach = choose(goal, realm, ambition, loyalty, strain, technique, mastery)
        if realm < approach.minimum_realm:
            continue
        used.add(home)
        db.execute('SAVEPOINT enroll_regimen')
        db.execute('''INSERT INTO cultivation_regimens(person,approach,opened,due,technique,home)
            VALUES(?,?,?,?,?,?)''', (pid, approach.name, year, year + approach.duration, technique, home))
        identity = db.execute('SELECT last_insert_rowid()').fetchone()[0]
        if not reservations.acquire(db, pid, 'inner practice', 'regimen', identity, approach.name,
                                    scheduler.year_tick(year), scheduler.year_tick(year + approach.duration)):
            db.execute('ROLLBACK TO enroll_regimen')
            db.execute('RELEASE enroll_regimen')
            continue
        db.execute('RELEASE enroll_regimen')
        record(db, year, 'regimen_began', pid, f'Began {approach.name} in settlement #{home}')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    practice(world, year)
    enroll(world, year)


def inspect(db, person):
    """Inspect.

    Parameters: db, person.
    """
    for identity, name, opened, due, completed, result, technique in db.execute('''SELECT
        id,
        approach,
        opened,
        due,
        years_practiced,
        result,
        technique
    FROM cultivation_regimens WHERE person=? ORDER BY opened DESC,id DESC LIMIT 12''', (person,)):
        print(f'Regimen #{identity} | {name} | started {opened} | scheduled through {due} | {completed} years practiced' +
              (f' | technique #{technique}' if technique else '') + (f' | {result}' if result else ''))
        for year, progress, strain, note in db.execute('''SELECT
            year,
            effect,
            strain,
            note
        FROM regimen_practice
            WHERE regimen=? ORDER BY year DESC LIMIT 8''', (identity,)):
            print(f'  {year} | progress {progress:+} | strain {strain:+} | {note}')
