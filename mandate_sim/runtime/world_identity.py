"""Persistent save namespaces and explicit branch ancestry."""

from uuid import uuid4

SCHEMA = """
CREATE TABLE world_identity(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1), world_id TEXT NOT NULL UNIQUE,
    parent_world TEXT, parent_tick INTEGER CHECK(parent_tick>=0),
    assigned_tick INTEGER NOT NULL CHECK(assigned_tick>=0),
    CHECK(parent_world IS NULL OR parent_tick IS NOT NULL)
);
"""

FORK_SCHEMA = """
CREATE TABLE world_forks(
    child TEXT PRIMARY KEY, parent TEXT NOT NULL, parent_tick INTEGER NOT NULL CHECK(parent_tick>=0),
    CHECK(child<>parent)
);
"""


def install(db):
    """Install.

    Parameters: db.
    """
    tick = db.execute("SELECT value FROM meta WHERE key='day_tick'").fetchone()
    if tick is None:
        year = int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
        tick = year * 365
    else:
        tick = int(tick[0])
    db.execute('INSERT OR IGNORE INTO world_identity VALUES(1,?,NULL,NULL,?)', (str(uuid4()), tick))


def fork(db):
    """Fork.

    Parameters: db.
    """
    present = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='world_identity'").fetchone()
    if not present:
        return
    current = db.execute('SELECT world_id FROM world_identity WHERE singleton=1').fetchone()
    if not current:
        return
    tick = db.execute("SELECT value FROM meta WHERE key='day_tick'").fetchone()
    if tick is None:
        tick = int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0]) * 365
    else:
        tick = int(tick[0])
    child = str(uuid4())
    db.execute("""UPDATE world_identity SET world_id=?,parent_world=?,parent_tick=?,assigned_tick=?
        WHERE singleton=1""", (child, current[0], tick, tick))
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='world_forks'").fetchone():
        db.execute('INSERT INTO world_forks VALUES(?,?,?)', (child, current[0], tick))


def install_forks(db):
    """Install forks.

    Parameters: db.
    """
    db.execute("""INSERT OR IGNORE INTO world_forks(child,parent,parent_tick)
        SELECT world_id,parent_world,parent_tick FROM world_identity WHERE parent_world IS NOT NULL""")


def inspect(db):
    """Inspect.

    Parameters: db.
    """
    row = db.execute(
        'SELECT world_id,parent_world,parent_tick,assigned_tick FROM world_identity WHERE singleton=1').fetchone()
    if not row:
        print('World namespace not recorded.')
        return
    identity, parent, parent_tick, assigned = row
    print(f'World {identity} | assigned at tick {assigned}')
    if parent:
        print(f'Parent {parent} | fork tick {parent_tick}')
    current = identity
    seen = set()
    for _ in range(100):
        if current in seen:
            raise ValueError('World ancestry contains a cycle.')
        seen.add(current)
        prior = db.execute(
            'SELECT parent,parent_tick FROM world_forks WHERE child=?', (current,)).fetchone()
        if not prior:
            break
        if current != identity:
            print(f'Ancestor {prior[0]} | fork tick {prior[1]}')
        current = prior[0]
