"""Save backups, branch comparisons, and read-only checkpoint inspection."""

import sqlite3
import shutil
from contextlib import closing
from pathlib import Path


def open_readonly(path):
    """Open readonly.

    Parameters: path.
    """
    absolute = Path(path).expanduser().resolve()
    if not absolute.is_file():
        raise ValueError(f'Save does not exist: {absolute}')
    return sqlite3.connect(absolute.as_uri() + '?mode=ro', uri=True)


def reserve(path):
    """Reserve.

    Parameters: path.
    """
    target = Path(path).expanduser().resolve()
    try:
        with target.open('xb'):
            pass
    except FileExistsError as error:
        raise ValueError('Refusing to overwrite an existing save.') from error
    except OSError as error:
        raise ValueError(f'Unable to create save: {error}') from error
    return target


def verify_world(db, name):
    """Verify world.

    Parameters: db, name.
    """
    parsed = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone()
    if parsed is None:
        raise ValueError(f'Save has no Mandate metadata: {name}')
    labels = dict(db.execute('SELECT key,value FROM meta'))
    if not {'version', 'year', 'seed', 'preset'} <= labels.keys():
        raise ValueError(f'Save has incomplete Mandate metadata: {name}')
    return labels


def copy_connection(source, destination):
    """Copy connection.

    Parameters: source, destination.
    """
    destination = Path(destination).expanduser().resolve()
    pages = source.execute('PRAGMA page_count').fetchone()[0]
    page_size = source.execute('PRAGMA page_size').fetchone()[0]
    try:
        free = shutil.disk_usage(destination.parent).free
    except OSError as error:
        raise ValueError(f'Unable to inspect save destination: {error}') from error
    if free < pages * page_size + 1048576:
        raise ValueError('Insufficient free space for a complete save copy.')
    target = reserve(destination)
    try:
        with closing(sqlite3.connect(target)) as copy:
            source.backup(copy)
    except BaseException:
        # Only the exclusive destination created by reserve belongs to this call.
        # Retain it if Windows still has an open handle so the original error survives.
        try:
            target.unlink()
        except OSError:
            pass
        raise
    return target


def branch(path, destination):
    """Branch.

    Parameters: path, destination.
    """
    with closing(open_readonly(path)) as source:
        verify_world(source, path)
        target = copy_connection(source, destination)
    from mandate_sim.runtime import world_identity
    with closing(sqlite3.connect(target)) as copy:
        with copy:
            world_identity.fork(copy)
    return target


def backup(world, destination):
    """Backup.

    Parameters: world, destination.
    """
    if world.db.in_transaction:
        raise ValueError('Finish the current world transaction before saving a backup.')
    target = copy_connection(world.db, destination)
    print(f'Saved checkpoint to {target}')


def census(db):
    """Census.

    Parameters: db.
    """
    return db.execute('''SELECT
        year,
        population,
        births,
        deaths,
        breakthroughs,
        cultivators
    FROM yearly ORDER BY year DESC LIMIT 1''').fetchone()


def counts(db):
    """Counts.

    Parameters: db.
    """
    catalog = {
        'people': 'people', 'events': 'events', 'settlements': 'settlements', 'techniques': 'techniques',
        'organizations': 'organizations', 'households': 'households', 'decisions': 'decisions',
        'leagues': 'federations', 'schools': 'schools', 'roads': 'roads',
    }
    active = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    return {label: db.execute(f'SELECT count(*) FROM {table}').fetchone()[0] if table in active else None
            for label, table in catalog.items()}


def compare(world, path):
    """Compare.

    Parameters: world, path.
    """
    with closing(open_readonly(path)) as other:
        metadata = verify_world(other, path)
        now = verify_world(world.db, 'current world')
        earlier = census(other)
        current = census(world.db)
        print(f'Current save at year {current[0]:,} | checkpoint at year {earlier[0]:,}')
        print(f'Current seed {now["seed"]}, preset {now["preset"]} | '
              f'checkpoint seed {metadata["seed"]}, preset {metadata["preset"]}')
        labels = ('living', 'births in latest year', 'deaths in latest year',
                  'breakthroughs in latest year', 'cultivators')
        for label, left, right in zip(labels, current[1:], earlier[1:]):
            print(f'{label} | now {left:,} | checkpoint {right:,} | difference {left-right:+,}')
        left_counts = counts(world.db)
        right_counts = counts(other)
        for label, left in left_counts.items():
            right = right_counts[label]
            if left is not None and right is not None:
                print(f'{label} records | now {left:,} | checkpoint {right:,} | difference {left-right:+,}')
