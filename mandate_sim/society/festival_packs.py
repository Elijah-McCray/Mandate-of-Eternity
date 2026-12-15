"""Validated, persistent data packs for ordinary civic festivals."""

import json
import re
from pathlib import Path

SCHEMA = """
CREATE TABLE festival_definitions(
    key TEXT PRIMARY KEY, name TEXT NOT NULL, interval INTEGER NOT NULL CHECK(interval BETWEEN 2 AND 20),
    food INTEGER NOT NULL CHECK(food BETWEEN 1 AND 50), goods TEXT NOT NULL,
    priority TEXT NOT NULL, installed INTEGER NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1))
);
CREATE TABLE festival_pack_imports(
    id INTEGER PRIMARY KEY, year INTEGER NOT NULL, source TEXT NOT NULL, definitions INTEGER NOT NULL
);
"""

GOODS=('cloth','wood','ceramics','fittings','paper')
POLICIES=('granaries','roads','clinics','workshops')


def validate(item):
    if not isinstance(item,dict) or set(item)!={'key','name','interval','food','goods','priority'}:
        raise ValueError('Festival definitions require key, name, interval, food, goods and priority.')
    key,name=item['key'],item['name']
    if not isinstance(key,str) or not re.fullmatch(r'mod_[a-z0-9_]{1,40}',key):
        raise ValueError('Festival keys must begin with mod_ and contain lowercase letters, digits or underscores.')
    if not isinstance(name,str) or not 1<=len(name.strip())<=80 or not name.isprintable():
        raise ValueError('Festival names must be printable and at most 80 characters.')
    if type(item['interval']) is not int or not 2<=item['interval']<=20:
        raise ValueError('Festival interval must be 2-20 years.')
    if type(item['food']) is not int or not 1<=item['food']<=50:
        raise ValueError('Festival food rate must be 1-50 per thousand residents.')
    if item['goods'] not in GOODS or item['priority'] not in POLICIES:
        raise ValueError('Unknown festival goods or council policy.')
    return (key,name.strip(),item['interval'],item['food'],item['goods'],item['priority'])


def load(world, path):
    source=Path(path).expanduser().resolve()
    try:
        with source.open('rb') as stream:
            data=stream.read(65537)
    except OSError as error:
        raise ValueError(f'Unable to read festival pack: {error}') from error
    if len(data)>65536:
        raise ValueError('Festival pack exceeds 64 KiB.')
    document=json.loads(data)
    if not isinstance(document,dict) or document.get('version')!=1 or set(document)!={'version','festivals'}:
        raise ValueError('Expected a version 1 festival pack.')
    items=document['festivals']
    if not isinstance(items,list) or not 1<=len(items)<=100:
        raise ValueError('A pack must contain 1-100 festivals.')
    rows=[validate(item) for item in items]
    if len({row[0] for row in rows})!=len(rows):
        raise ValueError('Duplicate festival keys in pack.')
    with world.db:
        world.db.execute('BEGIN IMMEDIATE')
        for row in rows:
            if world.db.execute('SELECT 1 FROM festival_definitions WHERE key=?',(row[0],)).fetchone():
                raise ValueError(f'Festival key {row[0]} is already installed. Use a new key for revisions.')
            world.db.execute('INSERT INTO festival_definitions VALUES(?,?,?,?,?,?,?,1)',(*row,world.year))
        world.db.execute('INSERT INTO festival_pack_imports(year,source,definitions) VALUES(?,?,?)',
                         (world.year,str(source),len(rows)))
    print(f'Installed {len(rows)} festival definitions.')


def definitions(db, enabled_only=False):
    from mandate_sim.society.festivals import Festival
    sql='SELECT key,name,interval,food,goods,priority FROM festival_definitions'
    if enabled_only:
        sql+=' WHERE enabled=1'
    return tuple(Festival(*row) for row in db.execute(sql+' ORDER BY key'))


def toggle(world, key, enabled):
    if enabled not in (0,1):
        raise ValueError('Enable must be 0 or 1.')
    with world.db:
        world.db.execute('BEGIN IMMEDIATE')
        if not world.db.execute('UPDATE festival_definitions SET enabled=? WHERE key=?',(enabled,key)).rowcount:
            raise ValueError('Unknown installed festival key.')
        world.db.execute('INSERT INTO festival_pack_imports(year,source,definitions) VALUES(?,?,0)',
                         (world.year,f'{"enabled" if enabled else "disabled"}: {key}'))
    print(f'{key}: {"enabled" if enabled else "disabled"} for new traditions.')


def inspect(db):
    for key,name,interval,food,goods,priority,enabled in db.execute("""SELECT key,name,interval,food,goods,
        priority,enabled FROM festival_definitions ORDER BY key"""):
        print(f'{key} | {name} | every {interval} years | food {food}/1000 | {goods} | {priority} | enabled {enabled}')
