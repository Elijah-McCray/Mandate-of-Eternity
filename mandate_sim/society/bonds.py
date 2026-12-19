"""Persistent friendships, sworn bonds, and rivalries formed from encounters."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE social_bonds(
    first INTEGER NOT NULL REFERENCES people(id), second INTEGER NOT NULL REFERENCES people(id),
    kind TEXT NOT NULL CHECK(kind IN ('friends','sworn','rivals','estranged')),
    since INTEGER NOT NULL, evaluated INTEGER NOT NULL, PRIMARY KEY(first,second), CHECK(first<second)
);
CREATE INDEX social_bonds_second ON social_bonds(second,first);
CREATE TABLE bond_history(
    id INTEGER PRIMARY KEY, first INTEGER NOT NULL REFERENCES people(id), second INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, old_kind TEXT, new_kind TEXT NOT NULL, reason TEXT NOT NULL, CHECK(first<second)
);
CREATE INDEX bond_history_participants ON bond_history(first,second,year);
"""


@dataclass(frozen=True)
class Regard:
    """Regard data and behavior."""
    trust: int
    affection: int
    resentment: int
    commitment: bool
    interactions: int


def regard(edge):
    """Regard.

    Parameters: edge.
    """
    return Regard(edge[0], edge[1], edge[2], bool(edge[3]), edge[4])


def choose(old, left, right, encounter):
    """Choose.

    Parameters: old, left, right, encounter.
    """
    minimum_trust = min(left.trust, right.trust)
    minimum_warmth = min(left.affection, right.affection)
    greatest_resentment = max(left.resentment, right.resentment)
    shared = min(left.interactions, right.interactions)
    if encounter == 'betray' and old in ('friends', 'sworn'):
        return 'estranged', 'Betrayal broke an existing bond'
    if old == 'estranged' and encounter != 'reconcile':
        return None
    if shared >= 8 and minimum_trust >= 87 and minimum_warmth >= 42 and left.commitment and right.commitment:
        return 'sworn', 'Repeated cooperation and mutual commitment'
    if shared >= 5 and minimum_trust >= 65 and minimum_warmth >= 30 and greatest_resentment < 25:
        return 'friends', 'Mutual trust and warmth after repeated encounters'
    if old is None and shared >= 4 and greatest_resentment >= 70 and minimum_trust <= 32:
        return 'rivals', 'Repeated conflict and sustained resentment'
    if old in ('rivals', 'estranged') and encounter == 'reconcile' and greatest_resentment < 46:
        return 'friends', 'Reconciled a long-standing dispute'
    return None


def lookup(db, actor, target):
    """Lookup.

    Parameters: db, actor, target.
    """
    first, second = sorted((actor, target))
    row = db.execute('SELECT kind FROM social_bonds WHERE first=? AND second=?',
                     (first, second)).fetchone()
    return row[0] if row else None


def adjust(scores, factors, relation):
    """Adjust.

    Parameters: scores, factors, relation.
    """
    if relation is None:
        return
    factors['bond'] = relation
    if relation == 'sworn':
        scores['cooperate'] += 11
        if scores['betray'] > -1000:
            scores['betray'] -= 9
    elif relation == 'friends':
        scores['cooperate'] += 6
        if scores['make_agreement'] > -1000:
            scores['make_agreement'] += 5
    elif relation == 'rivals':
        scores['avoid'] += 6
        if scores['betray'] > -1000:
            scores['betray'] += 3
    else:
        scores['cooperate'] -= 8
        if scores['reconcile'] > -1000:
            scores['reconcile'] += 6


def update(db, year, actor, target, old, first_edge, second_edge, encounter):
    """Update.

    Parameters: db, year, actor, target, old, first_edge, second_edge, encounter.
    """
    result = choose(old, regard(first_edge), regard(second_edge), encounter)
    if result is None or result[0] == old:
        return
    new, reason = result
    first, second = sorted((actor, target))
    db.execute('''INSERT INTO social_bonds VALUES(?,?,?,?,?)
        ON CONFLICT(first,second) DO UPDATE SET kind=excluded.kind,since=excluded.since,
        evaluated=excluded.evaluated''', (first, second, new, year, year))
    db.execute('INSERT INTO bond_history(first,second,year,old_kind,new_kind,reason) VALUES(?,?,?,?,?,?)',
               (first, second, year, old, new, reason))
    record(db, year, 'social_bond', actor, f'Person #{target}: {new}. {reason}.')


def inspect(db, person):
    """Inspect.

    Parameters: db, person.
    """
    partners = db.execute('''SELECT CASE WHEN b.first=? THEN b.second ELSE b.first END,b.kind,b.since
        FROM social_bonds b WHERE b.first=? OR b.second=? ORDER BY b.since DESC LIMIT 35''',
                          (person, person, person)).fetchall()
    if not partners:
        print('No persistent bonds recorded.')
    for other, kind, since in partners:
        name, death = db.execute('SELECT name,death FROM people WHERE id=?', (other,)).fetchone()
        print(f'#{other} {name} | {kind} since {since}' +
              (f' | died {death}' if death is not None else ''))
