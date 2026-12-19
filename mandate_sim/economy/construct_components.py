"""Component maintenance and operating limits for civic constructs."""

SCHEMA = """
CREATE TABLE construct_components(
    machine INTEGER NOT NULL REFERENCES civic_constructs(id),
    component TEXT NOT NULL,
    integrity INTEGER NOT NULL CHECK(integrity BETWEEN 0 AND 100),
    PRIMARY KEY(machine,component)
);
CREATE TABLE construct_component_years(
    machine INTEGER NOT NULL REFERENCES civic_constructs(id),
    year INTEGER NOT NULL,
    component TEXT NOT NULL,
    before INTEGER NOT NULL CHECK(before BETWEEN 0 AND 100),
    after INTEGER NOT NULL CHECK(after BETWEEN 0 AND 100),
    fittings INTEGER NOT NULL CHECK(fittings>=0),
    result TEXT NOT NULL,
    PRIMARY KEY(machine,year,component),
    FOREIGN KEY(machine,component) REFERENCES construct_components(machine,component)
);
CREATE INDEX component_history ON construct_component_years(machine,year DESC);
"""

COMPONENTS = ('core', 'actuators', 'sensors')


def prepare(db, machine, year):
    """Service the weakest component before the construct attempts work."""
    db.executemany('INSERT OR IGNORE INTO construct_components VALUES(?,?,100)',
                   ((machine, part) for part in COMPONENTS))
    parts = db.execute('SELECT component,integrity FROM construct_components WHERE machine=? ORDER BY integrity,component',
                       (machine,)).fetchall()
    serviced = None
    if parts[0][1] < 55:
        site = db.execute('SELECT site FROM civic_constructs WHERE id=?', (machine,)).fetchone()[0]
        paid = db.execute("UPDATE craft_stock SET units=units-1 WHERE settlement=? AND product='fittings' AND units>0",
                          (site,)).rowcount
        if paid:
            serviced = parts[0][0]
    for part, before in parts:
        if part == serviced:
            after = min(100, before + 30)
            fittings = 1
            result = 'serviced'
        else:
            after = before
            fittings = 0
            result = 'inspected'
        db.execute(
            'UPDATE construct_components SET integrity=? WHERE machine=? AND component=?', (after, machine, part))
        db.execute('INSERT INTO construct_component_years VALUES(?,?,?,?,?,?,?)',
                   (machine, year, part, before, after, fittings, result))
    return min(row[0] for row in db.execute('SELECT integrity FROM construct_components WHERE machine=?', (machine,)))


def wear(db, machine, year, successful):
    """Wear components during an attempted service, retaining inspection evidence."""
    for part, loss in (('core', 2), ('actuators', 5), ('sensors', 3)):
        row = db.execute('SELECT integrity FROM construct_components WHERE machine=? AND component=?',
                         (machine, part)).fetchone()
        if not row:
            continue
        before = row[0]
        after = max(0, before - loss - (0 if successful else 2))
        db.execute(
            'UPDATE construct_components SET integrity=? WHERE machine=? AND component=?', (after, machine, part))
        db.execute('UPDATE construct_component_years SET after=?,result=result||? WHERE machine=? AND year=? AND component=?',
                   (after, '; operated' if successful else '; stalled', machine, year, part))


def inspect(db, machine, page=1):
    """Inspect.

    Parameters: db, machine, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for part, integrity in db.execute('SELECT component,integrity FROM construct_components WHERE machine=? ORDER BY component', (machine,)):
        print(f'{part} | integrity {integrity}/100')
    rows = db.execute('''SELECT
        year,
        component,
        before,
        after,
        fittings,
        result
    FROM construct_component_years
        WHERE machine=? ORDER BY year DESC,component LIMIT 16 OFFSET ?''', (machine, (page - 1) * 15)).fetchall()
    for year, part, before, after, fittings, result in rows[:15]:
        print(f'{year} | {part} {before}->{after} | fittings {fittings} | {result}')
    if len(rows) > 15:
        print(f'More component records on page {page+1}.')
