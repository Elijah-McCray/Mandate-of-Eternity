"""Personal promises with real obligations, deadlines, and trust consequences."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.cultivation import compatible, learn


SCHEMA = """
CREATE TABLE personal_oaths(
    id INTEGER PRIMARY KEY, giver INTEGER NOT NULL REFERENCES people(id),
    receiver INTEGER NOT NULL REFERENCES people(id),
    kind TEXT NOT NULL CHECK(kind IN ('instruction','aid')),
    promised INTEGER NOT NULL, due INTEGER NOT NULL, settled INTEGER,
    outcome TEXT CHECK(outcome IN ('kept','broken','released')),
    technique INTEGER REFERENCES techniques(id), amount INTEGER,
    CHECK(giver<>receiver),
    CHECK((settled IS NULL AND outcome IS NULL) OR (settled IS NOT NULL AND outcome IS NOT NULL))
);
CREATE UNIQUE INDEX current_personal_obligation ON personal_oaths(giver,receiver) WHERE settled IS NULL;
CREATE INDEX oath_schedule ON personal_oaths(due,id) WHERE settled IS NULL;
CREATE INDEX oaths_by_receiver ON personal_oaths(receiver,promised);
CREATE INDEX oaths_by_giver ON personal_oaths(giver,receiver,settled);
"""


def counterpart(db, pid):
    """Counterpart.

    Parameters: db, pid.
    """
    return db.execute('''SELECT p.home,p.death,p.root,p.physique,p.comprehension,p.loyalty,m.household,
        coalesce(h.savings,0) FROM people p
        LEFT JOIN household_members m ON m.person=p.id AND m.departed IS NULL AND m.role='partner'
        LEFT JOIN households h ON h.id=m.household WHERE p.id=?''', (pid,)).fetchone()


def find_instruction(db, giver, receiver, root, physique, skill):
    """Find instruction.

    Parameters: db, giver, receiver, root, physique, skill.
    """
    known = db.execute('''SELECT
        k.technique,
        t.affinity,
        t.difficulty,
        k.mastery
    FROM knowledge k JOIN techniques t ON t.id=k.technique WHERE k.person=? AND k.mastery>=42
          AND NOT EXISTS (SELECT 1 FROM knowledge learned
              WHERE learned.person=? AND learned.technique=k.technique)
        ORDER BY k.mastery DESC,k.technique LIMIT 6''', (giver, receiver)).fetchall()
    for technique, affinity, difficulty, mastery in known:
        if compatible(root, physique, affinity) and skill + mastery >= difficulty + 18:
            return technique
    return None


def propose(db, year):
    """Propose.

    Parameters: db, year.
    """
    friends = db.execute('''SELECT
        b.first,
        b.second,
        b.kind
    FROM social_bonds b
        JOIN people p ON p.id=b.first JOIN people q ON q.id=b.second
        WHERE b.kind IN ('friends','sworn') AND p.death IS NULL AND q.death IS NULL AND p.home=q.home
          AND (b.first*9199+b.second*101+?)%13=0 AND ?-p.birth>=18 AND ?-q.birth>=18
          AND NOT EXISTS (SELECT 1 FROM personal_oaths o WHERE
              ((o.giver=b.first AND o.receiver=b.second) OR (o.giver=b.second AND o.receiver=b.first))
              AND (o.settled IS NULL OR o.settled>=?-5))
        ORDER BY b.first,b.second''', (year * 277, year, year, year)).fetchall()
    for first, second, kind in friends:
        if create_obligation(db, year, first, second, kind):
            continue
        create_obligation(db, year, second, first, kind)


def create_obligation(db, year, giver, receiver, relation):
    """Create obligation.

    Parameters: db, year, giver, receiver, relation.
    """
    donor = counterpart(db, giver)
    other = counterpart(db, receiver)
    if donor[5] < 57:
        return False
    technique = find_instruction(db, giver, receiver, other[2], other[3], other[4])
    amount = None
    if technique is None:
        if relation != 'sworn' or donor[6] is None or other[6] is None or donor[6] == other[6]:
            return False
        if donor[7] < 20 or other[7] > 5:
            return False
        amount = min(6, donor[7] // 5)
    kind = 'instruction' if technique is not None else 'aid'
    identity = db.execute('''INSERT INTO personal_oaths(giver,receiver,kind,promised,due,technique,amount)
        VALUES(?,?,?,?,?,?,?)''', (giver, receiver, kind, year, year + 2, technique, amount)).lastrowid
    record(db, year, 'oath_promised', giver,
           f'Made an {kind} promise #{identity} to person #{receiver}')
    return True


def deliver_aid(db, donor, recipient, amount):
    """Deliver aid.

    Parameters: db, donor, recipient, amount.
    """
    if donor[6] is None or recipient[6] is None or donor[6] == recipient[6] or donor[7] < amount:
        return False
    db.execute('UPDATE households SET savings=savings-? WHERE id=?', (amount, donor[6]))
    db.execute('UPDATE households SET savings=savings+? WHERE id=?', (amount, recipient[6]))
    return True


def exchange(db, year, identity, giver, receiver, kind, technique, amount, donor, other):
    """Exchange.

    Parameters: db, year, identity, giver, receiver, kind, technique, amount, donor, other.
    """
    if kind == 'aid':
        return deliver_aid(db, donor, other, amount)
    knowledge = db.execute(
        'SELECT 1 FROM knowledge WHERE person=? AND technique=?', (receiver, technique)).fetchone()
    if knowledge:
        return True
    result = db.execute('''SELECT
        k.mastery,
        t.affinity,
        t.difficulty
    FROM knowledge k
        JOIN techniques t ON t.id=k.technique WHERE k.person=? AND k.technique=?''', (giver, technique)).fetchone()
    if not result or result[0] < 38 or not compatible(other[2], other[3], result[1]):
        return False
    return learn(db, year, receiver, technique, giver, mastery=20,
                 source_type='oath teaching', source_id=identity)


def resolve(db, year):
    """Resolve.

    Parameters: db, year.
    """
    items = db.execute('''SELECT
        id,
        giver,
        receiver,
        kind,
        technique,
        amount,
        due
    FROM personal_oaths
        WHERE settled IS NULL AND promised<? ORDER BY due,id''', (year,)).fetchall()
    for identity, giver, receiver, kind, technique, amount, due in items:
        donor = counterpart(db, giver)
        other = counterpart(db, receiver)
        if donor[1] is not None or other[1] is not None:
            settle(db, year, identity, giver, receiver, 'released')
            continue
        unavailable = db.execute('''SELECT 1 FROM away_residents WHERE person IN (?,?)
            UNION ALL SELECT 1 FROM illness_episodes WHERE resolved IS NULL AND person IN (?,?) LIMIT 1''',
                                 (giver, receiver, giver, receiver)).fetchone()
        if donor[0] == other[0] and not unavailable:
            if exchange(db, year, identity, giver, receiver, kind, technique, amount, donor, other):
                settle(db, year, identity, giver, receiver, 'kept')
                continue
        if year >= due:
            settle(db, year, identity, giver, receiver, 'released' if unavailable else 'broken')


def settle(db, year, identity, giver, receiver, outcome):
    """Settle.

    Parameters: db, year, identity, giver, receiver, outcome.
    """
    db.execute('UPDATE personal_oaths SET settled=?,outcome=? WHERE id=?', (year, outcome, identity))
    if outcome == 'kept':
        db.execute(
            'UPDATE relationships SET trust=min(100,trust+7) WHERE actor=? AND target=?', (receiver, giver))
    elif outcome == 'broken':
        db.execute('UPDATE relationships SET trust=max(0,trust-12),resentment=min(100,resentment+9) WHERE actor=? AND target=?',
                   (receiver, giver))
    record(db, year, 'oath_' + outcome, giver,
           f'Promise #{identity} to person #{receiver} was {outcome}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    resolve(db, year)
    propose(db, year)


def inspect(db, pid):
    """Inspect.

    Parameters: db, pid.
    """
    for identity, giver, receiver, kind, year, due, outcome, technique, amount in db.execute('''SELECT
        id,
        giver,
        receiver,
        kind,
        promised,
        due,
        outcome,
        technique,
        amount
    FROM personal_oaths
        WHERE giver=? OR receiver=? ORDER BY promised DESC,id DESC LIMIT 25''', (pid, pid)):
        obligation = f'teach technique #{technique}' if technique is not None else f'provide {amount} coins'
        print(f'Promise #{identity} | #{giver} to #{receiver} | {kind}, {obligation} | pledged {year} | ' +
              (outcome if outcome else f'due {due}'))
