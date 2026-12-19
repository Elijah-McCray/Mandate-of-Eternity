"""Stratified excavation records for surviving ruins."""
SCHEMA = """
CREATE TABLE excavation_layers(
    ruin INTEGER NOT NULL REFERENCES ruins(id), depth INTEGER NOT NULL CHECK(depth BETWEEN 1 AND 3),
    preservation INTEGER NOT NULL CHECK(preservation BETWEEN 1 AND 100),
    excavated INTEGER, finding INTEGER UNIQUE REFERENCES ruin_findings(id),
    PRIMARY KEY(ruin,depth), CHECK((excavated IS NULL)=(finding IS NULL))
);
"""


def prepare(db, ruin, integrity):
    """Prepare.

    Parameters: db, ruin, integrity.
    """
    if db.execute('SELECT 1 FROM excavation_layers WHERE ruin=?', (ruin,)).fetchone():
        return
    count = max(1, min(3, 1 + integrity // 35))
    db.executemany('INSERT INTO excavation_layers(ruin,depth,preservation) VALUES(?,?,?)',
                   ((ruin, depth, max(1, integrity - (depth - 1) * 9)) for depth in range(1, count + 1)))


def next_layer(db, ruin):
    """Next layer.

    Parameters: db, ruin.
    """
    return db.execute('''SELECT
        depth,
        preservation
    FROM excavation_layers WHERE ruin=? AND finding IS NULL
        ORDER BY depth LIMIT 1''', (ruin,)).fetchone()


def claim(db, ruin, depth, expedition, year):
    """Claim.

    Parameters: db, ruin, depth, expedition, year.
    """
    finding = db.execute('SELECT id FROM ruin_findings WHERE expedition=?',
                         (expedition,)).fetchone()[0]
    db.execute('UPDATE excavation_layers SET excavated=?,finding=? WHERE ruin=? AND depth=?',
               (year, finding, ruin, depth))
    if not next_layer(db, ruin):
        db.execute('UPDATE ruins SET exhausted=? WHERE id=?', (year, ruin))


def inspect(db, ruin):
    """Inspect.

    Parameters: db, ruin.
    """
    for depth, preservation, year, finding in db.execute('''SELECT
        depth,
        preservation,
        excavated,
        finding
    FROM excavation_layers WHERE ruin=? ORDER BY depth''', (ruin,)):
        print(f'Layer {depth} | preservation {preservation}' +
              (f' | excavated {year} | finding #{finding}' if finding is not None else ' | unexcavated'))
