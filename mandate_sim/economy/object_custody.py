"""Custody changes for durable objects, including household moves and succession."""

from mandate_sim.world import causal_effects, provenance
from mandate_sim.economy import object_dependencies

SCHEMA = """
CREATE TABLE object_custody_history(
    id INTEGER PRIMARY KEY, object INTEGER NOT NULL REFERENCES ordinary_objects(id), year INTEGER NOT NULL,
    household INTEGER REFERENCES households(id), school INTEGER REFERENCES schools(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), reason TEXT NOT NULL
);
CREATE INDEX object_custody_chain ON object_custody_history(object,year,id);
"""


def change(db, obj, year, household, school, town, reason):
    """Change.

    Parameters: db, obj, year, household, school, town, reason.
    """
    previous = db.execute('SELECT household,school,settlement FROM ordinary_objects WHERE id=?',
                          (obj,)).fetchone()
    db.execute('UPDATE ordinary_objects SET household=?,school=?,settlement=? WHERE id=?',
               (household, school, town, obj))
    db.execute('''INSERT INTO object_custody_history(object,year,household,school,settlement,reason)
        VALUES(?,?,?,?,?,?)''', (obj, year, household, school, town, reason))
    event = causal_effects.emit(db, 'ordinary object', obj, year, 'object_custody_changed', None,
                                f'Object #{obj}: {reason} in settlement #{town}', 'custody transfer')
    if previous != (household, school, town):
        object_dependencies.publish(db, obj, year, event,
                                    repair=(previous[0], previous[2]) != (household, town),
                                    reconstruction=(previous[1], previous[2]) != (school, town))
    return event


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    from mandate_sim.population import household_wills

    rows = db.execute('''SELECT o.id,o.household,o.school,o.settlement,h.home,h.dissolved,s.closed,
        NOT EXISTS(SELECT 1 FROM object_custody_history c WHERE c.object=o.id)
        FROM ordinary_objects o LEFT JOIN households h ON h.id=o.household LEFT JOIN schools s ON s.id=o.school
        WHERE o.retired IS NULL ORDER BY o.id''').fetchall()
    for obj, household, school, town, home, dissolved, closed, unrecorded in rows:
        if unrecorded:
            change(db, obj, year, household, school, town, 'first observed')
        if household is not None and dissolved is not None:
            bequest = household_wills.object_recipient(db, household, obj)
            if bequest:
                will, recipient, destination, cause = bequest
                event = change(db, obj, year, recipient, None,
                               destination, 'documented household bequest')
                provenance.link(db, event, cause, 'documented bequest')
                db.execute('UPDATE household_wills SET object_event=? WHERE id=?', (event, will))
                continue
            heir = db.execute('''SELECT
                h.id,
                h.home
            FROM households old JOIN people p
                ON p.mother IN (old.founder,old.partner) OR p.father IN (old.founder,old.partner)
                JOIN household_members m ON m.person=p.id AND m.departed IS NULL
                JOIN households h ON h.id=m.household AND h.dissolved IS NULL
                WHERE old.id=? AND p.death IS NULL ORDER BY p.birth,p.id LIMIT 1''', (household,)).fetchone()
            change(db, obj, year, heir[0] if heir else None, None, heir[1] if heir else town,
                   'inherited' if heir else 'community custody')
        elif household is not None and home != town:
            change(db, obj, year, household, None, home, 'household relocation')
        elif school is not None and closed is not None:
            change(db, obj, year, None, None, town, 'school closed')


def reuse(db, year, town, product, household=None, school=None):
    """Reuse.

    Parameters: db, year, town, product, household, school.
    """
    obj = db.execute('''SELECT
        id,
        condition
    FROM ordinary_objects WHERE settlement=? AND product=?
        AND household IS NULL AND school IS NULL AND retired IS NULL AND condition>=40
        ORDER BY condition DESC,id LIMIT 1''', (town, product)).fetchone()
    if not obj:
        return False
    identity, condition = obj
    if household is not None:
        price = max(1, condition // 12)
        if not db.execute('UPDATE households SET savings=savings-? WHERE id=? AND savings>=? AND dissolved IS NULL',
                          (price, household, price)).rowcount:
            return False
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (price, town))
    change(db, identity, year, household, school, town, 'community reallocation')
    return True


def inspect(db, obj, page=1):
    """Inspect.

    Parameters: db, obj, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for year, household, school, town, reason in db.execute('''SELECT
        year,
        household,
        school,
        settlement,
        reason
    FROM object_custody_history WHERE object=? ORDER BY year DESC,id DESC LIMIT 15 OFFSET ?''',
                                                            (obj, (page - 1) * 15)):
        print(f'{year} | household {household or "-"} | school {school or "-"} | town #{town} | {reason}')
