"""Personal gift assessments and referrals to compatible cultivation teachers."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.cultivation import compatible
from mandate_sim.cultivation.mentorship import enroll
from mandate_sim.cultivation.spirit_senses import CATALOG


SCHEMA = """
CREATE TABLE gift_assessments(
    person INTEGER PRIMARY KEY REFERENCES people(id), observer INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    roots INTEGER NOT NULL, signs INTEGER NOT NULL CHECK(signs>0),
    sense TEXT NOT NULL, certainty INTEGER NOT NULL CHECK(certainty BETWEEN 0 AND 100),
    CHECK(person<>observer)
);
CREATE INDEX gifts_by_observer ON gift_assessments(observer,year);
CREATE TABLE gift_referrals(
    person INTEGER PRIMARY KEY REFERENCES gift_assessments(person),
    due INTEGER NOT NULL, expires INTEGER NOT NULL, closed INTEGER,
    outcome TEXT CHECK(outcome IN ('placed','already studying','relocated','expired','deceased')),
    discipleship INTEGER UNIQUE REFERENCES discipleships(id), CHECK(expires>=due),
    CHECK((closed IS NULL)=(outcome IS NULL)),
    CHECK((outcome IS 'placed')=(discipleship IS NOT NULL))
);
CREATE INDEX open_gift_referrals ON gift_referrals(due,expires) WHERE closed IS NULL;
"""


GIFT_BITS = ((1, 'spirit physique'), (2, 'Dao bone'),
             (4, 'rare spiritual root'), (8, 'exceptional aptitude'))


def observers(db, year):
    """Observers.

    Parameters: db, year.
    """
    return db.execute('''SELECT
        a.person,
        p.home,
        a.sense,
        a.clarity
    FROM spirit_senses a
        JOIN people p ON p.id=a.person JOIN settlements s ON s.id=p.home
        WHERE a.clarity>=46 AND a.awakened<? AND p.death IS NULL AND s.shortage=0
          AND (a.person+?)%3=0
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY p.home,a.clarity DESC,p.id''', (year, year)).fetchall()


def candidates(db, home, year):
    """Candidates.

    Parameters: db, home, year.
    """
    return db.execute('''SELECT
        p.id,
        p.root,
        p.physique,
        p.bone,
        p.aptitude,
        p.comprehension
    FROM people p WHERE p.home=? AND p.death IS NULL AND p.birth BETWEEN ?-22 AND ?-15
          AND (p.root>=6 OR p.physique>0 OR p.bone>0 OR (p.root>0 AND p.aptitude>=97))
          AND NOT EXISTS (SELECT 1 FROM gift_assessments a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
        ORDER BY p.physique DESC,p.bone DESC,p.aptitude DESC,p.id LIMIT 16''', (home, year, year)).fetchall()


def assess(db, year):
    """Assess.

    Parameters: db, year.
    """
    assessed = set()
    for observer, home, name, clarity in observers(db, year):
        if home in assessed:
            continue
        sense = CATALOG.get(name)
        if sense is None:
            continue
        for pid, root, physique, bone, aptitude, comprehension in candidates(db, home, year):
            if pid == observer:
                continue
            affinity = root in sense.affinity
            signs = int(bool(physique)) + 2 * int(bool(bone) and clarity >= 55)
            signs += 4 * int(root >= 6 and (affinity or clarity >= 70))
            signs += 8 * int(aptitude >= 97 and comprehension >= 60 and clarity >= 62)
            if not signs:
                continue
            certainty = min(100, clarity + comprehension // 8 + 5 * affinity)
            observed_root = root if affinity or certainty >= 76 else 0
            db.execute('INSERT INTO gift_assessments VALUES(?,?,?,?,?,?,?,?)',
                       (pid, observer, home, year, observed_root, signs, name, certainty))
            db.execute('INSERT INTO gift_referrals(person,due,expires) VALUES(?,?,?)',
                       (pid, year + 1, year + 5))
            assessed.add(home)
            record(db, year, 'spiritual_gift_assessed', pid,
                   f'Person #{observer} recognized spiritual gifts in settlement #{home}')
            break


def match(db, home, year, person, root, physique, comprehension):
    """Match.

    Parameters: db, home, year, person, root, physique, comprehension.
    """
    options = db.execute('''SELECT
        p.id,
        k.technique,
        k.mastery,
        t.affinity,
        t.difficulty
    FROM people p JOIN knowledge k ON k.person=p.id JOIN techniques t ON t.id=k.technique
        WHERE p.home=? AND p.id<>? AND p.death IS NULL AND p.birth<=?-23 AND p.realm>=1
          AND p.loyalty>=50 AND k.mastery>=60 AND t.lost_year IS NULL
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND (SELECT count(*) FROM discipleships d WHERE d.mentor=p.id AND d.ended IS NULL)<2
        ORDER BY (t.affinity=?) DESC,k.mastery DESC,t.difficulty,p.id,k.technique LIMIT 24''',
                         (home, person, year, root)).fetchall()
    for mentor, technique, mastery, affinity, difficulty in options:
        if compatible(root, physique, affinity) and comprehension + 12 >= difficulty:
            return mentor, technique, mastery
    return None


def close(db, year, pid, outcome, discipleship=None):
    """Close.

    Parameters: db, year, pid, outcome, discipleship.
    """
    db.execute('UPDATE gift_referrals SET closed=?,outcome=?,discipleship=? WHERE person=?',
               (year, outcome, discipleship, pid))


def place(db, year):
    """Place.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT r.person,r.expires,a.settlement,p.home,p.death,p.birth,p.root,
        p.physique,p.comprehension,s.shortage,
        EXISTS(SELECT 1 FROM discipleships d WHERE d.student=p.id AND d.ended IS NULL),
        EXISTS(SELECT 1 FROM away_residents x WHERE x.person=p.id),
        EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        FROM gift_referrals r JOIN gift_assessments a ON a.person=r.person
        JOIN people p ON p.id=r.person LEFT JOIN settlements s ON s.id=p.home
        WHERE r.due<=? AND r.closed IS NULL ORDER BY r.due,a.certainty DESC,r.person''', (year,)).fetchall()
    placed = set()
    for pid, expires, origin, home, death, birth, root, physique, learning, shortage, studying, away, ill in rows:
        if death is not None:
            close(db, year, pid, 'deceased')
        elif studying:
            close(db, year, pid, 'already studying')
        elif home != origin:
            close(db, year, pid, 'relocated')
        elif year > expires:
            close(db, year, pid, 'expired')
        elif not (shortage or away or ill) and year - birth >= 16 and home not in placed:
            teacher = match(db, home, year, pid, root, physique, learning)
            if teacher is not None:
                mentor, technique, mastery = teacher
                identity = enroll(db, year, mentor, pid, technique, home, mastery, 'gift referral')
                close(db, year, pid, 'placed', identity)
                placed.add(home)
                record(db, year, 'spiritual_gift_referral', pid,
                       f'Gift referral placed person #{pid} with mentor #{mentor} in discipleship #{identity}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    place(db, year)
    assess(db, year)


def inspect(db, pid):
    """Inspect.

    Parameters: db, pid.
    """
    result = db.execute('''SELECT
        a.observer,
        a.settlement,
        a.year,
        a.roots,
        a.signs,
        a.sense,
        a.certainty,
        r.due,
        r.closed,
        r.outcome,
        r.discipleship
    FROM gift_assessments a
        JOIN gift_referrals r ON r.person=a.person WHERE a.person=?''', (pid,)).fetchone()
    if result is None:
        print(f'Person #{pid} has no recorded gift assessment.')
        return
    observer, home, year, root, signs, sense, certainty, due, closed, outcome, identity = result
    labels = ', '.join(label for bit, label in GIFT_BITS if bit & signs)
    print(f'Year {year} | person #{observer} used {sense} at settlement #{home} | confidence {certainty}/100')
    print(f'Observed {labels}' + (f' | root affinity {root}' if root else ''))
    status = f'{outcome} in {closed}' if outcome is not None else f'pending from year {due}'
    print(f'Referral {status}' + (f' | discipleship #{identity}' if identity is not None else ''))
