"""Sect ranks, contributions, trials, and leadership policy."""

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE sect_charters(
    organization INTEGER PRIMARY KEY REFERENCES organizations(id),
    doctrine TEXT NOT NULL CHECK(doctrine IN ('archives','outreach','seclusion','expeditions')),
    changed INTEGER NOT NULL, revision INTEGER NOT NULL CHECK(revision>0)
);
CREATE TABLE sect_responsibilities(
    organization INTEGER NOT NULL REFERENCES organizations(id), person INTEGER NOT NULL REFERENCES people(id),
    rank TEXT NOT NULL CHECK(rank IN ('initiate','disciple','steward','elder')),
    merit INTEGER NOT NULL DEFAULT 0 CHECK(merit>=0), changed INTEGER NOT NULL,
    PRIMARY KEY(organization,person)
);
CREATE INDEX sect_responsibility_by_person ON sect_responsibilities(person,organization);
CREATE TABLE sect_contributions(
    organization INTEGER NOT NULL REFERENCES organizations(id), person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, kind TEXT NOT NULL, points INTEGER NOT NULL CHECK(points>0),
    PRIMARY KEY(organization,person,year,kind)
);
CREATE TABLE sect_trials(
    id INTEGER PRIMARY KEY, organization INTEGER NOT NULL REFERENCES organizations(id),
    year INTEGER NOT NULL, evaluator INTEGER NOT NULL REFERENCES people(id), focus TEXT NOT NULL,
    slots INTEGER NOT NULL, UNIQUE(organization,year)
);
CREATE TABLE sect_trial_results(
    trial INTEGER NOT NULL REFERENCES sect_trials(id), person INTEGER NOT NULL REFERENCES people(id),
    score INTEGER NOT NULL, outcome TEXT NOT NULL CHECK(outcome IN ('distinction','passed','failed')),
    PRIMARY KEY(trial,person)
);
"""

MERIT_VALUES = {
    'technique_invented': 12, 'technique_rediscovered': 10, 'manuscript_written': 6,
    'artifact_forged': 8, 'tonic_brewed': 4, 'expedition_returned': 5, 'breakthrough': 4,
    'formation_built': 8, 'talismans_written': 4,
}


def register(db, year):
    """Register.

    Parameters: db, year.
    """
    db.execute('''INSERT OR IGNORE INTO sect_charters
        SELECT id,'outreach',?,1 FROM organizations WHERE kind='sect' AND dissolved IS NULL''', (year,))
    db.execute('''INSERT OR IGNORE INTO sect_responsibilities(organization,person,rank,changed)
        SELECT m.organization,m.person,'initiate',? FROM memberships m
        JOIN organizations o ON o.id=m.organization AND o.dissolved IS NULL
        WHERE m.kind='sect' ''', (year,))


def credit(db, oid, pid, year, kind, amount):
    """Credit.

    Parameters: db, oid, pid, year, kind, amount.
    """
    added = db.execute('''INSERT OR IGNORE INTO sect_contributions VALUES(?,?,?,?,?)''',
                       (oid, pid, year, kind, amount)).rowcount
    if added:
        db.execute('UPDATE sect_responsibilities SET merit=merit+? WHERE organization=? AND person=?',
                   (amount, oid, pid))


def recognize_work(db, year):
    """Recognize work.

    Parameters: db, year.
    """
    kinds = tuple(MERIT_VALUES)
    rows = db.execute(f'''SELECT DISTINCT m.organization,e.person,e.kind FROM events e
        JOIN memberships m ON m.person=e.person AND m.kind='sect'
        JOIN organizations o ON o.id=m.organization AND o.dissolved IS NULL
        WHERE e.year=? AND e.kind IN ({",".join("?" for _ in kinds)})
        ORDER BY m.organization,e.person,e.kind''', (year, *kinds)).fetchall()
    for oid, pid, kind in rows:
        credit(db, oid, pid, year, kind, MERIT_VALUES[kind])


def doctrine(db, year):
    """Doctrine.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        o.id,
        o.leader,
        o.home,
        k.doctrine,
        s.shortage,
        s.qi
    FROM sect_charters k JOIN organizations o ON o.id=k.organization
        JOIN settlements s ON s.id=o.home WHERE o.dissolved IS NULL AND (o.id+?)%6=0
        ORDER BY o.id''', (year,)).fetchall()
    for oid, leader, home, current, shortage, qi in rows:
        residents = db.execute('''SELECT count(*) FROM sect_responsibilities r
            JOIN people p ON p.id=r.person WHERE r.organization=? AND p.death IS NULL AND p.home=?''',
                               (oid, home)).fetchone()[0]
        archives = db.execute('SELECT count(*) FROM manuscripts WHERE organization=? AND expires>=?',
                              (oid, year)).fetchone()[0]
        sites = db.execute('SELECT count(*) FROM spirit_sites WHERE home=? AND cooldown_until<=?',
                           (home, year)).fetchone()[0]
        if shortage:
            selected = 'seclusion'
        elif residents < 7:
            selected = 'outreach'
        elif archives * 6 < residents:
            selected = 'archives'
        elif sites and residents >= 10:
            selected = 'expeditions'
        else:
            selected = 'seclusion' if qi >= 65 else 'outreach'
        if selected != current:
            db.execute('UPDATE sect_charters SET doctrine=?,changed=?,revision=revision+1 WHERE organization=?',
                       (selected, year, oid))
            record(db, year, 'sect_doctrine', leader,
                   f'Sect #{oid} shifted its charter priority to {selected}')


def yearly_trials(world, year):
    """Yearly trials.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    hosts = db.execute('''SELECT
        o.id,
        o.home,
        o.leader,
        c.doctrine
    FROM organizations o
        JOIN people p ON p.id=o.leader JOIN settlements s ON s.id=o.home
        JOIN sect_charters c ON c.organization=o.id
        WHERE o.kind='sect' AND o.dissolved IS NULL AND p.death IS NULL AND p.home=o.home
          AND s.shortage=0 AND (o.id+?)%7=0 ORDER BY o.id''', (year,)).fetchall()
    for oid, home, evaluator, focus in hosts:
        students = db.execute('''SELECT p.id,p.realm,p.aptitude,p.comprehension,r.merit,p.root,
            coalesce((SELECT max(k.mastery) FROM knowledge k WHERE k.person=p.id),0)
            FROM sect_responsibilities r JOIN people p ON p.id=r.person
            WHERE r.organization=? AND p.home=? AND p.death IS NULL AND p.id<>? AND ?-p.birth>=16
              AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
            ORDER BY r.changed,r.merit DESC,p.id LIMIT 12''', (oid, home, evaluator, year)).fetchall()
        if not students:
            continue
        tid = db.execute('''INSERT INTO sect_trials(organization,year,evaluator,focus,slots)
            VALUES(?,?,?,?,?)''', (oid, year, evaluator, focus, len(students))).lastrowid
        for pid, realm, aptitude, comprehension, merit, root, mastery in students:
            roll = rng_for(seed, 'sect-trial', tid, pid).randrange(-14, 15)
            score = aptitude // 4 + comprehension // 4 + \
                min(20, merit // 2) + realm * 6 + mastery // 5 + roll
            if focus == 'archives':
                score += mastery // 8
            elif focus == 'seclusion':
                score += realm * 4
            elif focus == 'outreach':
                score += 8 if root else 0
            passed = 'distinction' if score >= 77 else 'passed' if score >= 49 else 'failed'
            db.execute('INSERT INTO sect_trial_results VALUES(?,?,?,?)', (tid, pid, score, passed))
            if passed != 'failed':
                credit(db, oid, pid, year, 'trial', 8 if passed == 'distinction' else 4)
        record(db, year, 'sect_trial', evaluator,
               f'Sect #{oid} held trial #{tid} for {len(students)} members')


def promote(db, year):
    """Promote.

    Parameters: db, year.
    """
    scores = db.execute('''SELECT r.organization,r.person,r.rank,r.merit,p.realm,
            coalesce((SELECT max(k.mastery) FROM knowledge k WHERE k.person=p.id),0)
        FROM sect_responsibilities r JOIN people p ON p.id=r.person JOIN organizations o ON o.id=r.organization
        WHERE p.death IS NULL AND o.dissolved IS NULL AND r.merit>=8 AND p.home=o.home
        ORDER BY r.organization,r.merit DESC,r.person''').fetchall()
    order = ('initiate', 'disciple', 'steward', 'elder')
    for oid, pid, old, merit, realm, mastery in scores:
        if merit >= 52 and realm >= 2 and mastery >= 50:
            preferred = 'elder'
        elif merit >= 28 and (realm >= 2 or mastery >= 40):
            preferred = 'steward'
        elif merit >= 8 and (realm >= 1 or mastery >= 22):
            preferred = 'disciple'
        else:
            continue
        if order.index(preferred) <= order.index(old):
            continue
        db.execute('UPDATE sect_responsibilities SET rank=?,changed=? WHERE organization=? AND person=?',
                   (preferred, year, oid, pid))
        record(db, year, 'sect_promotion', pid,
               f'Promoted from {old} to {preferred} in sect #{oid}')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    register(world.db, year)
    recognize_work(world.db, year)
    doctrine(world.db, year)
    yearly_trials(world, year)
    promote(world.db, year)


def inspect(db, oid):
    """Inspect.

    Parameters: db, oid.
    """
    charter = db.execute(
        'SELECT doctrine,changed,revision FROM sect_charters WHERE organization=?', (oid,)).fetchone()
    if charter is None:
        print('No sect charter has been recorded for that organization.')
        return
    focus, year, revision = charter
    print(f'Sect #{oid} | charter priority {focus} since {year} | revision {revision}')
    for pid, name, rank, merit, changed in db.execute('''SELECT
        p.id,
        p.name,
        r.rank,
        r.merit,
        r.changed
    FROM sect_responsibilities r JOIN people p ON p.id=r.person WHERE r.organization=?
        ORDER BY p.death IS NOT NULL,r.merit DESC,p.id LIMIT 30''', (oid,)):
        print(f'  #{pid} {name} | {rank} since {changed} | merit {merit}')
    for tid, year, evaluator, focus, slots in db.execute('''SELECT
        id,
        year,
        evaluator,
        focus,
        slots
    FROM sect_trials
            WHERE organization=? ORDER BY year DESC,id DESC LIMIT 12''', (oid,)):
        print(f'Trial #{tid} | year {year} | judged by #{evaluator} | {focus} | {slots} participants')
