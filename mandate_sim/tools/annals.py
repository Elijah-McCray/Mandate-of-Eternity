"""An indexed public chronicle with geographic and institutional references."""

import re
import sqlite3


SCHEMA = """
CREATE TABLE annal_entries(
    event INTEGER PRIMARY KEY REFERENCES events(id), year INTEGER NOT NULL, kind TEXT NOT NULL,
    person INTEGER REFERENCES people(id), home INTEGER REFERENCES settlements(id), narrative TEXT NOT NULL
);
CREATE INDEX annals_date ON annal_entries(year DESC,event DESC);
CREATE INDEX annals_category ON annal_entries(kind,year DESC,event DESC);
CREATE INDEX annals_home ON annal_entries(home,year DESC,event DESC);
CREATE TABLE annal_references(
    event INTEGER NOT NULL REFERENCES annal_entries(event), domain TEXT NOT NULL,
    identifier INTEGER NOT NULL, PRIMARY KEY(event,domain,identifier)
);
CREATE INDEX lookup_annal_reference ON annal_references(domain,identifier,event);
CREATE TABLE annal_cursor(singleton INTEGER PRIMARY KEY CHECK(singleton=1), indexed_id INTEGER NOT NULL);
INSERT INTO annal_cursor VALUES(1,0);
"""


DOMAINS = {
    'settlement': 'settlement', 'town': 'settlement', 'person': 'person', 'household': 'household',
    'artifact': 'artifact', 'technique': 'technique', 'sect': 'organization', 'clan': 'organization',
    'organization': 'organization', 'expedition': 'expedition', 'league': 'league', 'journey': 'journey',
    'case': 'case', 'caravan': 'caravan', 'school': 'school', 'workshop': 'workshop',
}

REFERENCE = re.compile(r'\b(' + '|'.join(DOMAINS) + r')\s+#(\d+)\b', re.IGNORECASE)
EXCLUDED = ('birth', 'death')


def install(db):
    """Install.

    Parameters: db.
    """
    try:
        db.execute('''CREATE VIRTUAL TABLE annal_terms USING fts5(
            narrative,kind,content='annal_entries',content_rowid='event',tokenize='unicode61'
        )''')
    except sqlite3.OperationalError as error:
        if 'no such module' not in str(error).lower():
            raise


def fulltext_available(db):
    """Fulltext available.

    Parameters: db.
    """
    return db.execute("SELECT 1 FROM sqlite_master WHERE name='annal_terms' AND type='table'").fetchone() is not None


def references(text):
    """References.

    Parameters: text.
    """
    return {(DOMAINS[label.lower()], int(identity)) for label, identity in REFERENCE.findall(text)}


def index(db, limit=15000):
    """Index.

    Parameters: db, limit.
    """
    marker = db.execute('SELECT indexed_id FROM annal_cursor WHERE singleton=1').fetchone()[0]
    # Limit public events, while advancing over demographics with no Python work.
    rows = db.execute('''SELECT
        e.id,
        e.year,
        e.kind,
        e.person,
        p.home,
        e.detail
    FROM events e
        LEFT JOIN people p ON p.id=e.person
        WHERE e.id>? AND e.kind NOT IN (?,?) ORDER BY e.id LIMIT ?''', (marker, *EXCLUDED, limit)).fetchall()
    if rows:
        db.executemany('INSERT INTO annal_entries VALUES(?,?,?,?,?,?)', rows)
        if fulltext_available(db):
            db.executemany('INSERT INTO annal_terms(rowid,narrative,kind) VALUES(?,?,?)',
                           ((eid, text, kind) for eid, _, kind, _, _, text in rows))
        db.executemany('INSERT INTO annal_references VALUES(?,?,?)',
                       ((eid, domain, key) for eid, _, _, _, _, text in rows for domain, key in sorted(references(text))))
    if len(rows) >= limit:
        last = rows[-1][0]
    else:
        last = db.execute('SELECT coalesce(max(id),0) FROM events').fetchone()[0]
    db.execute('UPDATE annal_cursor SET indexed_id=? WHERE singleton=1', (last,))
    return len(rows)


def backfill(world, batches):
    """Backfill.

    Parameters: world, batches.
    """
    if not 1 <= batches <= 100:
        raise ValueError('Use 1 to 100 archive batches.')
    total = 0
    for _ in range(batches):
        with world.db:
            world.db.execute('BEGIN IMMEDIATE')
            size = index(world.db)
        total += size
        if size < 15000:
            break
    print(f'Indexed {total:,} eligible chronicle events.')


def conditions(db, text, kind, start, end, area, entity):
    """Conditions.

    Parameters: db, text, kind, start, end, area, entity.
    """
    terms = ['a.year BETWEEN ? AND ?']
    args = [start, end]
    join = ''
    if text:
        if fulltext_available(db):
            join = ' JOIN annal_terms ON annal_terms.rowid=a.event'
            terms.append('annal_terms MATCH ?')
            args.append('"' + text.replace('"', '""') + '"')
        else:
            terms.append('(instr(lower(a.narrative),lower(?))>0 OR lower(a.kind)=lower(?))')
            args.extend((text, text))
    if kind:
        terms.append('a.kind=?')
        args.append(kind)
    if area is not None:
        terms.append("""(a.home=? OR a.event IN (SELECT event FROM annal_references
            WHERE domain='settlement' AND identifier=?))""")
        args.extend((area, area))
    if entity:
        domain, identity = entity
        if domain == 'person':
            terms.append("""(a.person=? OR a.event IN (SELECT event FROM annal_references
                WHERE domain='person' AND identifier=?) OR a.event IN
                (SELECT event FROM decisions WHERE target=? AND event IS NOT NULL))""")
            args.extend((identity, identity, identity))
        else:
            terms.append(
                'a.event IN (SELECT event FROM annal_references WHERE domain=? AND identifier=?)')
            args.extend((domain, identity))
    return join, ' AND '.join(terms), args


def search(db, text, kind, start, end, area, topic, page):
    """Search.

    Parameters: db, text, kind, start, end, area, topic, page.
    """
    join, where, values = conditions(db, text, kind, start, end, area, topic)
    rows = db.execute('SELECT a.event,a.year,a.kind,a.person,a.home,a.narrative FROM annal_entries a' +
                      join + ' WHERE ' + where + ' ORDER BY a.year DESC,a.event DESC LIMIT 30 OFFSET ?',
                      (*values, (page - 1) * 30)).fetchall()
    if not rows:
        print('No indexed entries match.')
    for eid, year, category, person, home, narrative in rows:
        print(f'#{eid} | year {year} | {category}' +
              (f' | person #{person}' if person else '') +
              (f' | settlement #{home}' if home else '') + f' | {narrative}')
    last = db.execute('SELECT indexed_id FROM annal_cursor').fetchone()[0]
    newest = db.execute('SELECT coalesce(max(id),0) FROM events').fetchone()[0]
    if newest > last:
        print(f'Index through event #{last:,}. Use annals-index to catch up.')


def command(world, args):
    """Command.

    Parameters: world, args.
    """
    fields = {'kind': None, 'from': -1000000, 'to': world.year,
              'town': None, 'page': 1, 'topic': None}
    keywords = []
    options = iter(args)
    for word in options:
        if not word.startswith('--'):
            keywords.append(word)
            continue
        name = word[2:]
        if name not in fields:
            raise ValueError(f'Unknown annals option: {word}')
        value = next(options, None)
        if value is None:
            raise ValueError(f'{word} needs a value.')
        if name == 'topic':
            category, separator, identity = value.partition('/')
            if not separator or category not in DOMAINS:
                raise ValueError('Use a topic such as person/42, sect/2 or settlement/1.')
            fields[name] = (DOMAINS[category], int(identity))
        elif name == 'kind':
            fields[name] = value
        else:
            fields[name] = int(value)
    if fields['page'] < 1 or fields['from'] > fields['to']:
        raise ValueError('Use a positive page and a start year before the end year.')
    search(world.db, ' '.join(keywords), fields['kind'], fields['from'], fields['to'], fields['town'],
           fields['topic'], fields['page'])
