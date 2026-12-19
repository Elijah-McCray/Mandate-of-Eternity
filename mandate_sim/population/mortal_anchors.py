"""Mortal life continuity through work, household and place."""
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE mortal_anchors(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    kind TEXT NOT NULL CHECK(kind IN ('vocation','household','home')),
    subject TEXT NOT NULL, formed INTEGER NOT NULL, last_year INTEGER NOT NULL,
    strength INTEGER NOT NULL CHECK(strength BETWEEN 0 AND 100),
    ended INTEGER, reason TEXT
);
CREATE UNIQUE INDEX active_mortal_anchor ON mortal_anchors(person,kind) WHERE ended IS NULL;
CREATE TABLE mortal_anchor_changes(
    anchor INTEGER NOT NULL REFERENCES mortal_anchors(id), year INTEGER NOT NULL,
    before INTEGER NOT NULL, after INTEGER NOT NULL, reason TEXT NOT NULL,
    PRIMARY KEY(anchor,year)
);
CREATE INDEX mortal_anchor_person ON mortal_anchors(person,formed DESC);
"""


def subjects(db, person, home):
    """Subjects.

    Parameters: db, person, home.
    """
    result = {'home': str(home)}
    household = db.execute('SELECT household FROM household_members WHERE person=? AND departed IS NULL',
                           (person,)).fetchone()
    if household:
        result['household'] = str(household[0])
    trade = db.execute('SELECT profession FROM professions WHERE person=?', (person,)).fetchone()
    if trade:
        result['vocation'] = trade[0]
    return result


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    people = db.execute("""SELECT
        id,
        home,
        death
    FROM people WHERE
        (death=? AND EXISTS(SELECT 1 FROM mortal_anchors a WHERE a.person=people.id AND a.ended IS NULL))
        OR (death IS NULL AND birth<=?-18 AND (id+?)%5=0) ORDER BY id""", (year, year, year)).fetchall()
    for person, home, death in people:
        present = {} if death is not None else subjects(db, person, home)
        active = db.execute('''SELECT
            id,
            kind,
            subject,
            strength
        FROM mortal_anchors
            WHERE person=? AND ended IS NULL ORDER BY id''', (person,)).fetchall()
        retained = set()
        for identity, kind, subject, before in active:
            if present.get(kind) != subject:
                after = max(0, before - 25) if death is None else 0
                reason = 'end of life' if death is not None else 'changed ' + kind
                db.execute('UPDATE mortal_anchors SET strength=?,last_year=?,ended=?,reason=? WHERE id=?',
                           (after, year, year, reason, identity))
            else:
                after = min(100, before + 2)
                reason = 'continued ' + kind
                retained.add(kind)
                db.execute('UPDATE mortal_anchors SET strength=?,last_year=? WHERE id=?',
                           (after, year, identity))
            db.execute('INSERT INTO mortal_anchor_changes VALUES(?,?,?,?,?)',
                       (identity, year, before, after, reason))
        for kind, subject in present.items():
            if kind in retained:
                continue
            identity = db.execute('''INSERT INTO mortal_anchors(person,kind,subject,formed,last_year,strength)
                VALUES(?,?,?,?,?,30)''', (person, kind, subject, year, year)).lastrowid
            db.execute('INSERT INTO mortal_anchor_changes VALUES(?,?,?,?,?)',
                       (identity, year, 0, 30, 'formed'))


def support(db, person):
    """Support.

    Parameters: db, person.
    """
    value = db.execute('''SELECT coalesce(sum(strength),0) FROM mortal_anchors
        WHERE person=? AND ended IS NULL''', (person,)).fetchone()[0]
    return min(12, value // 20)


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT
        a.kind,
        a.subject,
        a.formed,
        a.strength,
        a.ended,
        a.reason,
        c.year,
        c.before,
        c.after,
        c.reason
    FROM mortal_anchors a JOIN mortal_anchor_changes c ON c.anchor=a.id WHERE a.person=?
        ORDER BY c.year DESC,a.id DESC LIMIT 16 OFFSET ?''', (person, (page - 1) * 15)).fetchall()
    for kind, subject, formed, strength, ended, reason, year, before, after, change in rows[:15]:
        print(f'{year} | {kind} {subject} | {before}->{after} | {change}' +
              (f' | ended {ended}' if ended is not None else ''))
    if len(rows) > 15:
        print(f'More records on page {page+1}.')
