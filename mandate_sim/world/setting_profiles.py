"""Named, atomic world-setting profiles."""
import json
from pathlib import Path
from mandate_sim.world import rules

SCHEMA = """
CREATE TABLE setting_profiles(
    name TEXT PRIMARY KEY, created INTEGER NOT NULL, values_json TEXT NOT NULL
);
CREATE TABLE profile_applications(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL REFERENCES setting_profiles(name),
    year INTEGER NOT NULL, changed INTEGER NOT NULL CHECK(changed>=0)
);
"""


def validate(values):
    """Validate.

    Parameters: values.
    """
    if not isinstance(values, dict) or not values:
        raise ValueError('Profile must contain settings.')
    for key, value in values.items():
        rule = rules.SETTINGS.get(key)
        if rule is None or type(value) is not int or not rule.minimum <= value <= rule.maximum:
            raise ValueError(f'Invalid profile setting {key}.')
    return values


def save(world, name, values=None):
    """Save.

    Parameters: world, name, values.
    """
    if not name or len(name) > 64 or not all(c.isalnum() or c in '-_' for c in name):
        raise ValueError('Use a profile name of up to 64 letters, digits, hyphens or underscores.')
    if values is None:
        values = {key: rules.get(world.db, key) for key in rules.SETTINGS}
    validate(values)
    with world.db:
        if world.db.execute('SELECT 1 FROM setting_profiles WHERE name=?', (name,)).fetchone():
            raise ValueError('Profile already exists.')
        world.db.execute('INSERT INTO setting_profiles VALUES(?,?,?)',
                         (name, world.year, json.dumps(values, sort_keys=True)))


def load(db, name):
    """Load.

    Parameters: db, name.
    """
    row = db.execute('SELECT values_json FROM setting_profiles WHERE name=?', (name,)).fetchone()
    if not row:
        raise ValueError('Unknown profile.')
    return validate(json.loads(row[0]))


def apply(world, name):
    """Apply.

    Parameters: world, name.
    """
    db = world.db
    values = load(db, name)
    with db:
        db.execute('BEGIN IMMEDIATE')
        changed = 0
        for key, value in sorted(values.items()):
            before = rules.get(db, key)
            if before == value:
                continue
            db.execute('''INSERT INTO world_settings VALUES(?,?,?) ON CONFLICT(key)
                DO UPDATE SET value=excluded.value,changed=excluded.changed''', (key, value, world.year))
            db.execute('INSERT INTO setting_changes(key,year,before_value,after_value) VALUES(?,?,?,?)',
                       (key, world.year, before, value))
            changed += 1
        db.execute('INSERT INTO profile_applications(name,year,changed) VALUES(?,?,?)',
                   (name, world.year, changed))
    print(f'Applied {name}: {changed} settings changed.')


def command(world, args):
    """Command.

    Parameters: world, args.
    """
    if not args or args == ['list']:
        for name, year in world.db.execute('SELECT name,created FROM setting_profiles ORDER BY name'):
            print(f'{name} | saved {year}')
    elif len(args) == 2 and args[0] == 'save':
        save(world, args[1])
    elif len(args) == 2 and args[0] == 'apply':
        apply(world, args[1])
    elif len(args) == 2 and args[0] == 'show':
        print(json.dumps(load(world.db, args[1]), indent=2, sort_keys=True))
    elif len(args) == 3 and args[0] == 'import':
        path = Path(args[2])
        if path.stat().st_size > 65536:
            raise ValueError('Profile file is too large.')
        save(world, args[1], json.loads(path.read_text(encoding='utf-8-sig')))
    elif len(args) == 3 and args[0] == 'export':
        values = load(world.db, args[1])
        with Path(args[2]).open('x', encoding='utf-8') as output:
            json.dump(values, output, indent=2, sort_keys=True)
    else:
        raise ValueError('Use profile list, save/show/apply NAME, or import/export NAME FILE.')
