"""Install immutable hospitality customs and record the visits that use them."""

import re
from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import content_packs


SCHEMA = """
CREATE TABLE hospitality_customs(
    key TEXT PRIMARY KEY, name TEXT NOT NULL, policy TEXT NOT NULL,
    minimum_trust INTEGER NOT NULL CHECK(minimum_trust BETWEEN 15 AND 90),
    food INTEGER NOT NULL CHECK(food BETWEEN 2 AND 8),
    dish TEXT, trust_gain INTEGER NOT NULL CHECK(trust_gain BETWEEN 1 AND 6),
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), installed INTEGER NOT NULL, source TEXT NOT NULL
);
CREATE TABLE hospitality_custom_visits(
    visit INTEGER PRIMARY KEY REFERENCES hospitality_visits(id),
    custom TEXT NOT NULL REFERENCES hospitality_customs(key), trust_gain INTEGER NOT NULL CHECK(trust_gain>0)
);
CREATE INDEX hospitality_custom_history ON hospitality_custom_visits(custom,visit DESC);
"""

POLICIES = ('granaries', 'roads', 'clinics', 'workshops')
DISHES = ('reed broth', 'preserved greens', 'festival tea')


@dataclass(frozen=True)
class Custom:
    """Custom data and behavior."""
    key: str
    name: str
    policy: str
    minimum_trust: int
    food: int
    dish: str | None
    trust_gain: int


def validate(item):
    """Validate.

    Parameters: item.
    """
    if not isinstance(item, dict) or set(item) != set(Custom.__dataclass_fields__):
        raise ValueError('Hospitality custom has missing or unknown fields.')
    key, name = item['key'], item['name']
    if not isinstance(key, str) or not re.fullmatch(r'mod_[a-z0-9_]{1,40}', key):
        raise ValueError(
            'Hospitality keys must begin with mod_ and use lowercase letters, digits or underscores.')
    if not isinstance(name, str) or not name.isprintable() or not 1 <= len(name.strip()) <= 80:
        raise ValueError('Hospitality names must be printable and at most 80 characters.')
    if item['policy'] not in POLICIES or (item['dish'] is not None and item['dish'] not in DISHES):
        raise ValueError('Unknown settlement policy or prepared dish.')
    for field, lower, upper in (('minimum_trust', 15, 90), ('food', 2, 8), ('trust_gain', 1, 6)):
        if type(item[field]) is not int or not lower <= item[field] <= upper:
            raise ValueError(f'{field} must be an integer from {lower} to {upper}.')
    return Custom(**{**item, 'name': name.strip()})


def load(world, path):
    """Load.

    Parameters: world, path.
    """
    source, items = content_packs.read(path, 'hospitality')
    customs = [validate(item) for item in items]
    if len({item.key for item in customs}) != len(customs):
        raise ValueError('Duplicate hospitality keys in pack.')
    with world.db:
        world.db.execute('BEGIN IMMEDIATE')
        for item in customs:
            if world.db.execute('SELECT 1 FROM hospitality_customs WHERE key=?', (item.key,)).fetchone():
                raise ValueError(f'Custom {item.key} already exists. Use a new key for a revision.')
            world.db.execute('INSERT INTO hospitality_customs VALUES(?,?,?,?,?,?,?,1,?,?)',
                             (item.key, item.name, item.policy, item.minimum_trust, item.food, item.dish, item.trust_gain,
                              world.year, str(source)))
    print(f'Installed {len(customs)} hospitality customs.')


def set_enabled(world, key, enabled):
    """Set enabled.

    Parameters: world, key, enabled.
    """
    if enabled not in (0, 1):
        raise ValueError('Use 1 to enable or 0 to disable.')
    with world.db:
        if not world.db.execute('UPDATE hospitality_customs SET enabled=? WHERE key=?', (enabled, key)).rowcount:
            raise ValueError('Unknown hospitality custom.')
    print(f'{key} {"enabled" if enabled else "disabled"} for new visits.')


def definitions(db):
    """Definitions.

    Parameters: db.
    """
    customs = {}
    for row in db.execute("""SELECT
        key,
        name,
        policy,
        minimum_trust,
        food,
        dish,
        trust_gain
    FROM hospitality_customs WHERE enabled=1 ORDER BY policy,minimum_trust DESC,key"""):
        item = Custom(*row)
        customs.setdefault(item.policy, []).append(item)
    return customs


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for key, name, policy, trust, food, dish, gain, enabled, visits in page_rows(db, """
        SELECT c.key,c.name,c.policy,c.minimum_trust,c.food,c.dish,c.trust_gain,c.enabled,
            (SELECT count(*) FROM hospitality_custom_visits v WHERE v.custom=c.key)
        FROM hospitality_customs c ORDER BY c.key
    """, (), page):
        print(f'{key} | {name} | {policy} | trust {trust}, food {food}, dish {dish or "optional"} '
              f'| trust gain {gain} | {"enabled" if enabled else "disabled"} | {visits} visits')
