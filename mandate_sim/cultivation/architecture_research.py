"""Versioned fictional foundation designs, evidence and local transmission."""

from mandate_sim.runtime import scheduler, tasks, reservations
from mandate_sim.economy.workshops import adjust
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get

SCHEMA = """
CREATE TABLE architecture_research(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), parent TEXT NOT NULL,
    author INTEGER NOT NULL REFERENCES people(id), result TEXT, closed INTEGER
);
CREATE TABLE architecture_versions(
    name TEXT PRIMARY KEY, family TEXT NOT NULL, parent TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>1), author INTEGER NOT NULL REFERENCES people(id),
    evidence INTEGER NOT NULL UNIQUE REFERENCES architecture_research(work), published INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity BETWEEN 1 AND 200),
    complexity INTEGER NOT NULL CHECK(complexity>0), upkeep INTEGER NOT NULL CHECK(upkeep>=0),
    recovery INTEGER NOT NULL CHECK(recovery>0), ceiling INTEGER NOT NULL CHECK(ceiling BETWEEN 1 AND 10)
);
CREATE TABLE architecture_access(
    person INTEGER NOT NULL REFERENCES people(id), name TEXT NOT NULL REFERENCES architecture_versions(name),
    learned INTEGER NOT NULL, teacher INTEGER NOT NULL REFERENCES people(id), PRIMARY KEY(person,name)
);
CREATE TABLE architecture_adoptions(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), target TEXT NOT NULL REFERENCES architecture_versions(name),
    previous TEXT NOT NULL, result TEXT, closed INTEGER
);
CREATE TABLE architecture_lessons(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), name TEXT NOT NULL REFERENCES architecture_versions(name),
    student INTEGER NOT NULL REFERENCES people(id), closed INTEGER, result TEXT
);
"""


def design(db, name):
    """Design.

    Parameters: db, name.
    """
    from mandate_sim.cultivation import foundations

    if name in foundations.DESIGNS:
        return foundations.DESIGNS[name]
    row = db.execute("""SELECT
        capacity,
        complexity,
        upkeep,
        recovery,
        ceiling,
        revision,
        family
    FROM architecture_versions WHERE name=?""", (name,)).fetchone()
    if not row:
        raise ValueError('Unknown foundation architecture')
    return foundations.Design(name, *row)


def known(db, person):
    """Known.

    Parameters: db, person.
    """
    return [design(db, name) for name, in db.execute(
        'SELECT name FROM architecture_access WHERE person=? ORDER BY learned,name', (person,))]


def transmit(db, year):
    """Transmit.

    Parameters: db, year.
    """
    pairs = db.execute("""SELECT
        a.name,
        a.person,
        p.id
    FROM architecture_access a
        JOIN people t ON t.id=a.person JOIN people p ON p.home=t.home
        JOIN foundation_structures f ON f.person=p.id
        WHERE t.death IS NULL AND p.death IS NULL AND p.realm>=1 AND p.comprehension>=55
          AND a.learned<? AND p.id<>t.id AND (p.id+t.id+?)%11=0
          AND NOT EXISTS(SELECT 1 FROM architecture_access x WHERE x.person=p.id AND x.name=a.name)
          AND NOT EXISTS(SELECT 1 FROM away_residents x WHERE x.person=t.id OR x.person=p.id)
        ORDER BY a.name,p.id,a.person""", (year, year)).fetchall()
    for name, teacher, student in pairs:
        if db.execute('SELECT 1 FROM architecture_access WHERE person=? AND name=?', (student, name)).fetchone():
            continue
        if db.execute("""SELECT 1 FROM architecture_lessons WHERE student=? AND name=? AND closed IS NULL""",
                      (student, name)).fetchone():
            continue
        if db.execute("""SELECT 1 FROM work_orders WHERE actor IN (?,?) AND status='active'""",
                      (teacher, student)).fetchone():
            continue
        site = db.execute('SELECT home FROM people WHERE id=?', (teacher,)).fetchone()[0]
        db.execute('SAVEPOINT architecture_lesson')
        try:
            if not adjust(db, site, 'paper', -1) or tasks.obstacle(db, student, site):
                raise tasks.Unavailable('Student or materials unavailable')
            work = tasks.start(db, actor=teacher, site=site, activity='teach architecture', slot='instruction',
                               now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR,
                               context={'name': name, 'student': student}, motive='teach a documented foundation design')
            if not work or not reservations.acquire(db, student, 'instruction', 'work', work, 'architecture lesson',
                                                    scheduler.year_tick(year), scheduler.year_tick(year + 1)):
                raise tasks.Unavailable('Lesson time unavailable')
            db.execute('INSERT INTO architecture_lessons(work,name,student) VALUES(?,?,?)',
                       (work, name, student))
        except tasks.Unavailable:
            db.execute('ROLLBACK TO architecture_lesson')
        finally:
            db.execute('RELEASE architecture_lesson')


def teach(db, order):
    """Teach.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        name,
        student
    FROM architecture_lessons WHERE work=? AND closed IS NULL""",
                     (order.id,)).fetchone()
    if not row or row != (order.context['name'], order.context['student']):
        return tasks.Outcome('Lesson superseded', 'interrupted', 0)
    name, student = row
    if tasks.obstacle(db, student, order.site) or not db.execute(
            'SELECT 1 FROM architecture_access WHERE person=? AND name=?', (order.actor, name)).fetchone():
        return tasks.Outcome('Lesson participants unavailable', 'interrupted', 0)
    db.execute('INSERT OR IGNORE INTO architecture_access VALUES(?,?,?,?)',
               (student, name, year, order.actor))
    db.execute("UPDATE architecture_lessons SET closed=?,result='learned' WHERE work=?", (year, order.id))
    return tasks.Outcome(f'Student #{student} learned {name}')


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    if not get(db, 'foundation-research'):
        return
    transmit(db, year)
    candidates = db.execute("""SELECT
        p.id,
        p.home,
        f.design,
        f.control
    FROM foundation_structures f
        JOIN people p ON p.id=f.person WHERE p.death IS NULL AND p.realm BETWEEN 2 AND 4
          AND f.phase='established' AND f.control>=60 AND f.arrears=0 AND (p.id+?)%9=0
          AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id AND w.status='active')
          AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
        ORDER BY f.control DESC,p.id""", (year,)).fetchall()
    for person, site, parent, control in candidates:
        if design(db, parent).revision >= 5:
            continue
        existing = db.execute('SELECT count(*) FROM architecture_research WHERE author=? AND closed>=?',
                              (person, year - 8)).fetchone()[0]
        if existing:
            continue
        work = tasks.start(db, actor=person, site=site, activity='research foundation', slot='inner practice',
                           now=scheduler.year_tick(year), duration=2 * scheduler.DAYS_PER_YEAR, qi=6,
                           motive='study structural trade-offs', context={'parent': parent})
        if work:
            db.execute('INSERT INTO architecture_research(work,parent,author) VALUES(?,?,?)',
                       (work, parent, person))


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    from mandate_sim.cultivation import foundations

    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        r.parent,
        f.design,
        f.control,
        f.integrity,
        p.comprehension
    FROM architecture_research r JOIN foundation_structures f ON f.person=r.author
        JOIN people p ON p.id=r.author WHERE r.work=? AND r.closed IS NULL""", (order.id,)).fetchone()
    if not row or row[0] != row[1] or row[0] != order.context['parent']:
        db.execute("UPDATE architecture_research SET closed=?,result='superseded' WHERE work=?",
                   (year, order.id))
        return tasks.Outcome('foundation changed during research', 'interrupted', 50)
    parent, _, control, integrity, mind = row
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    roll = rng_for(seed, 'architecture-research', order.id, order.actor).randrange(100)
    chance = min(90, max(10, 20 + control // 3 + mind // 4 - (100 - integrity) // 4))
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
    ).fetchone():
        principles = db.execute(
            'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
            (order.site,),
        ).fetchone()[0]
        if principles:
            chance = min(92, chance + min(12, principles * 2))
    if roll >= chance:
        db.execute("UPDATE architecture_research SET closed=?,result='inconclusive' WHERE work=?",
                   (year, order.id))
        return tasks.Outcome(f'No reproducible design, roll {roll}/{chance}', 'failed')
    base = design(db, parent)
    family = base.family or base.name
    name = f'{family} / {order.actor}-{order.id}'
    revision = base.revision + 1
    db.execute("UPDATE architecture_research SET closed=?,result='published' WHERE work=?", (year, order.id))
    db.execute("""INSERT INTO architecture_versions VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
               (name, family, parent, revision, order.actor, order.id, year, min(200, base.capacity + 3),
                base.complexity + 2, base.upkeep + 1, base.recovery, base.ceiling))
    db.execute('INSERT INTO architecture_access VALUES(?,?,?,?)',
               (order.actor, name, year, order.actor))
    record(db, year, 'foundation_design_published', order.actor,
           f'Published {name}, derived from {parent}')
    return tasks.Outcome(f'Published {name}, roll {roll}/{chance}')


def can_support(family, support):
    """Can support.

    Parameters: family, support.
    """
    if family == 'external vessel':
        return bool(support.get('artifact'))
    if family == 'formation lattice':
        return bool(support.get('formation'))
    if family == 'dual reservoir':
        return support.get('channels', 0) >= 2
    return True


def plan_adoptions(db, year):
    """Plan adoptions.

    Parameters: db, year.
    """
    from mandate_sim.cultivation import foundations

    if not get(db, 'foundation-research'):
        return

    rows = db.execute("""SELECT DISTINCT p.id,p.home,f.design,f.capacity,f.control,p.ambition,
        p.birth+p.lifespan-?,p.progress FROM architecture_access a JOIN people p ON p.id=a.person
        JOIN foundation_structures f ON f.person=p.id WHERE p.death IS NULL AND f.phase='established'
          AND f.arrears=0 AND f.control>=65 AND p.progress>=15 AND (p.id+?)%5=0
          AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id AND w.status='active')
          AND NOT EXISTS(SELECT 1 FROM away_residents x WHERE x.person=p.id)
        ORDER BY p.id""", (year, year)).fetchall()
    for person, site, previous, capacity, control, ambition, left, progress in rows:
        if left < 25 or ambition < 65:
            continue
        support = foundations.available_support(db, person)
        options = [d for d in known(db, person) if d.name != previous and d.capacity >= capacity + 3 and
                   can_support(d.family, support) and d.upkeep <= 3]
        if not options:
            continue
        target = max(options, key=lambda d: (d.capacity - d.upkeep * 4 - d.complexity // 5, d.name))
        work = tasks.start(db, actor=person, site=site, activity='adopt architecture', slot='inner practice',
                           now=scheduler.year_tick(year), duration=3 * scheduler.DAYS_PER_YEAR, qi=8,
                           motive=f'rebuild {previous} using {target.name}', context={'previous': previous, 'target': target.name})
        if work:
            from mandate_sim.cultivation import structure_work
            structure_work.invest(db, work, person, 15)
            db.execute('INSERT INTO architecture_adoptions(work,target,previous) VALUES(?,?,?)',
                       (work, target.name, previous))


def adopt(db, order):
    """Adopt.

    Parameters: db, order.
    """
    from mandate_sim.cultivation import foundations, structure_work

    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        a.target,
        a.previous,
        f.design,
        f.control
    FROM architecture_adoptions a
        JOIN foundation_structures f ON f.person=? WHERE a.work=? AND a.closed IS NULL""",
                     (order.actor, order.id)).fetchone()
    if (not row or row[1] != row[2] or row[:2] != (order.context['target'], order.context['previous']) or
            not structure_work.current(db, order)):
        return tasks.Outcome('Architecture superseded', 'interrupted', 50)
    target, previous, _, control = row
    selected = design(db, target)
    support = foundations.available_support(db, order.actor)
    access = db.execute('SELECT 1 FROM architecture_access WHERE person=? AND name=?',
                        (order.actor, target)).fetchone()
    if not access or not can_support(selected.family, support):
        return tasks.Outcome('Required design support unavailable', 'interrupted', 50)
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    roll = rng_for(seed, 'architecture-adoption', order.actor, order.id).randrange(100)
    if roll >= min(95, 20 + control):
        db.execute(
            'UPDATE foundation_structures SET defects=min(100,defects+3) WHERE person=?', (order.actor,))
        return tasks.Outcome('Reconstruction incomplete', 'failed')
    structure_work.release_support(db, order.actor, year, 'adopted a researched design')
    db.execute("""UPDATE foundation_structures SET design=?,revision=?,capacity=?,built=?,
        phase='unstable',remaining=?,integrity=max(35,integrity-8),arrears=0,decision=?
        WHERE person=?""", (target, selected.revision, selected.capacity, year, selected.recovery,
                            f'adopted from {previous}', order.actor))
    foundations.bind_support(db, order.actor, year, selected.family, support)
    foundations.history(db, order.actor, year, f'adopted {target}')
    db.execute("UPDATE architecture_adoptions SET closed=?,result='adopted' WHERE work=?", (year, order.id))
    return tasks.Outcome(f'Adopted {target}; consolidation required')


def close(db, order, year, status, tick):
    """Close.

    Parameters: db, order, year, status, tick.
    """
    if order.activity == 'teach architecture':
        row = db.execute('SELECT student FROM architecture_lessons WHERE work=?',
                         (order.id,)).fetchone()
        if row:
            reservations.release(db, row[0], 'instruction', 'work', order.id, tick, status)
        db.execute('UPDATE architecture_lessons SET closed=?,result=? WHERE work=? AND closed IS NULL',
                   (year, status, order.id))
        return
    table = {'research foundation': 'architecture_research',
             'adopt architecture': 'architecture_adoptions'}.get(order.activity)
    if table:
        db.execute(f'UPDATE {table} SET closed=?,result=? WHERE work=? AND closed IS NULL',
                   (year, status, order.id))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for name, parent, revision, year, capacity, complexity, upkeep in db.execute("""SELECT
        v.name,
        v.parent,
        v.revision,
        a.learned,
        v.capacity,
        v.complexity,
        v.upkeep
    FROM architecture_access a
        JOIN architecture_versions v ON v.name=a.name WHERE a.person=? ORDER BY a.learned DESC,v.name
        LIMIT 15 OFFSET ?""", (person, (page - 1) * 15)):
        print(f'{name} v{revision} | from {parent} | learned {year} | capacity {capacity}'
              f' | complexity {complexity} | upkeep {upkeep}')
