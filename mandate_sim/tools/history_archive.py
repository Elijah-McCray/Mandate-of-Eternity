"""Checksummed, non-destructive exports of retained historical events."""

import gzip
import hashlib
import json
from pathlib import Path

SCHEMA = """
CREATE TABLE history_archives(
    id INTEGER PRIMARY KEY, path TEXT NOT NULL, first_year INTEGER NOT NULL, last_year INTEGER NOT NULL,
    schema_version INTEGER NOT NULL, records INTEGER NOT NULL CHECK(records>=0),
    checksum TEXT NOT NULL, created_tick INTEGER NOT NULL CHECK(created_tick>=0),
    world_id TEXT NOT NULL, UNIQUE(path,checksum), CHECK(last_year>=first_year)
);
CREATE TABLE history_archive_members(
    archive INTEGER NOT NULL REFERENCES history_archives(id),
    event INTEGER NOT NULL REFERENCES events(id), PRIMARY KEY(archive,event)
);
CREATE INDEX archive_event_lookup ON history_archive_members(event,archive);
"""

VERSION = 1

MEMBER_MIGRATION = """
DROP INDEX IF EXISTS archive_event_lookup;
ALTER TABLE history_archive_members RENAME TO history_archive_members_legacy;
CREATE TABLE history_archive_members(
    archive INTEGER NOT NULL REFERENCES history_archives(id),
    event INTEGER NOT NULL CHECK(event>0), PRIMARY KEY(archive,event)
);
INSERT INTO history_archive_members SELECT archive,event FROM history_archive_members_legacy;
DROP TABLE history_archive_members_legacy;
CREATE INDEX archive_event_lookup ON history_archive_members(event,archive);
"""


def encode(value):
    """Encode.

    Parameters: value.
    """
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')


def export(world, destination, first, last):
    """Export.

    Parameters: world, destination, first, last.
    """
    if first < 0 or last < first or last > world.year:
        raise ValueError('Choose a committed, nonnegative year range.')
    if world.db.in_transaction:
        raise ValueError('Finish the current transaction before exporting.')
    path = Path(destination).expanduser().resolve()
    identity = world.db.execute(
        'SELECT world_id FROM world_identity WHERE singleton=1').fetchone()[0]
    digest = hashlib.sha256()
    created = False
    try:
        with world.db:
            world.db.execute('BEGIN IMMEDIATE')
            archive = world.db.execute("""INSERT INTO history_archives(path,first_year,last_year,schema_version,
                records,checksum,created_tick,world_id) VALUES(?,?,?,?,0,'',?,?)""",
                                       (str(path), first, last, VERSION, world.day_tick, identity)).lastrowid
            with path.open('xb') as raw:
                created = True
                with gzip.GzipFile(fileobj=raw, mode='wb', mtime=0) as out:
                    header = encode({'type': 'header', 'version': VERSION,
                                    'world': identity, 'first': first, 'last': last})
                    out.write(header)
                    digest.update(header)
                    count = 0
                    cursor = world.db.execute("""SELECT
                        id,
                        year,
                        kind,
                        person,
                        detail
                    FROM events
                        WHERE year BETWEEN ? AND ? ORDER BY year,id""", (first, last))
                    for event, year, kind, person, detail in cursor:
                        links = world.db.execute("""SELECT
                            cause,
                            relation
                        FROM world_event_links
                            WHERE effect=? ORDER BY cause,relation""", (event,)).fetchall()
                        line = encode({'type': 'event', 'id': event, 'year': year, 'kind': kind,
                                       'person': person, 'detail': detail, 'causes': links})
                        out.write(line)
                        digest.update(line)
                        world.db.execute(
                            'INSERT INTO history_archive_members VALUES(?,?)', (archive, event))
                        count += 1
                    checksum = digest.hexdigest()
                    out.write(encode({'type': 'footer', 'records': count, 'sha256': checksum}))
            world.db.execute('UPDATE history_archives SET records=?,checksum=? WHERE id=?',
                             (count, checksum, archive))
    except BaseException:
        if created:
            try:
                path.unlink()
            except OSError:
                pass
        raise
    print(f'Archived {count:,} events to {path} | SHA-256 {checksum}')


def read(path, event=None, visit=None):
    """Read.

    Parameters: path, event, visit.
    """
    digest = hashlib.sha256()
    count = 0
    header = None
    footer = None
    match = None
    with gzip.open(Path(path).expanduser(), 'rb') as source:
        for line in source:
            if footer is not None:
                raise ValueError('Unexpected data after archive footer.')
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError('Invalid archive record.')
            kind = item.get('type')
            if header is None:
                if kind != 'header' or item.get('version') != VERSION:
                    raise ValueError('Unsupported history archive.')
                header = item
                digest.update(line)
            elif kind == 'event':
                digest.update(line)
                count += 1
                if visit is not None:
                    visit(item)
                if event is not None and item.get('id') == event:
                    match = item
            elif kind == 'footer':
                footer = item
            else:
                raise ValueError('Invalid archive record.')
    if not header or not footer or footer.get('records') != count or footer.get('sha256') != digest.hexdigest():
        raise ValueError('History archive checksum or record count mismatch.')
    return header, count, digest.hexdigest(), match


def registered(db, archive, event=None, visit=None):
    """Registered.

    Parameters: db, archive, event, visit.
    """
    row = db.execute("""SELECT
        path,
        first_year,
        last_year,
        schema_version,
        records,
        checksum,
        world_id
    FROM history_archives WHERE id=?""", (archive,)).fetchone()
    if not row:
        raise ValueError('No such registered archive.')
    path, first, last, version, records, checksum, world = row
    header, count, actual, match = read(path, event, visit)
    if (header.get('world'), header.get('first'), header.get('last'), header.get('version'), count, actual) != \
            (world, first, last, version, records, checksum):
        raise ValueError(f'Archive #{archive} does not match its registered manifest.')
    return match


def resolve(db, event):
    """Resolve a historical event without granting the simulation access to archive contents."""
    live = db.execute('SELECT id,year,kind,person,detail FROM events WHERE id=?',
                      (event,)).fetchone()
    if live:
        return dict(zip(('id', 'year', 'kind', 'person', 'detail'), live)), None
    errors = []
    for archive, in db.execute('SELECT archive FROM history_archive_members WHERE event=? ORDER BY archive DESC',
                               (event,)):
        try:
            item = registered(db, archive, event)
            if item is not None:
                return item, archive
            errors.append(f'#{archive}: event absent')
        except (OSError, ValueError, EOFError) as error:
            errors.append(f'#{archive}: {error}')
    if errors:
        raise ValueError('Registered archives unavailable: ' + '; '.join(errors))
    return None, None


def search(db, first, last, text='', page=1, *, include_live=False):
    """Search history and retain a bounded page of distinct event IDs."""
    import heapq

    if first < 0 or last < first or not 1 <= page <= 1000:
        raise ValueError('Choose a valid year range and page from 1 to 1000.')
    limit = page * 15 + 1
    heap = []
    retained = set()
    needle = text.casefold()

    def collect(item, source):
        """Collect.

        Parameters: item, source.
        """
        if not first <= item['year'] <= last or needle not in (item['kind'] + ' ' + (item['detail'] or '')).casefold():
            return
        key = (item['year'], item['id'])
        if item['id'] in retained:
            return
        if len(heap) == limit and key <= heap[0][:2]:
            return
        if len(heap) == limit:
            removed = heapq.heappop(heap)
            retained.remove(removed[1])
        heapq.heappush(heap, (*key, item, source))
        retained.add(item['id'])

    if include_live:
        for event, year, kind, person, detail in db.execute("""SELECT
            id,
            year,
            kind,
            person,
            detail
        FROM events WHERE year BETWEEN ? AND ? ORDER BY year DESC,id DESC""", (first, last)):
            collect({'id': event, 'year': year, 'kind': kind,
                    'person': person, 'detail': detail}, 'live')
            if len(heap) == limit:
                break

    failures = []
    archives = db.execute("""SELECT id FROM history_archives WHERE last_year>=? AND first_year<=?
        ORDER BY id DESC""", (first, last)).fetchall()
    for archive, in archives:
        # Do not publish any results from an archive until its manifest is verified.
        # A failed archive must not contaminate the retained result set.
        before_heap, before_retained = heap.copy(), retained.copy()
        try:
            registered(db, archive, visit=lambda item: collect(item, f'archive #{archive}'))
        except (OSError, ValueError, EOFError, KeyError, TypeError) as error:
            heap[:] = before_heap
            retained.clear()
            retained.update(before_retained)
            failures.append((archive, str(error)))
    ordered = sorted(heap, key=lambda entry: entry[:2], reverse=True)
    start = (page - 1) * 15
    for year, event, item, source in ordered[start:start + 15]:
        print(f'#{event} | {year} | {item["kind"]} | {item["detail"]} | {source}')
    if not ordered[start:start + 15]:
        print('No matching events on this page.')
    if len(ordered) > start + 15:
        print(f'More results on page {page+1}.')
    for archive, error in failures:
        print(f'Archive #{archive} skipped: {error}')


def inspect_file(path, event=None):
    """Inspect file.

    Parameters: path, event.
    """
    header, count, checksum, match = read(path, event)
    print(
        f'Archive v{header["version"]} | world {header["world"]} | years {header["first"]}-{header["last"]}')
    print(f'{count:,} events | SHA-256 {checksum}')
    if event is not None:
        if match is None:
            print(f'Event #{event} is absent from this archive.')
        else:
            print(f'#{event} | {match["year"]} | {match["kind"]} | {match["detail"]}')
            for cause, relation in match['causes']:
                print(f'  Cause #{cause} | {relation}')


def inspect(db, event, page=1):
    """Inspect.

    Parameters: db, event, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for archive, path, first, last, checksum in db.execute("""SELECT
        a.id,
        a.path,
        a.first_year,
        a.last_year,
        a.checksum
    FROM history_archive_members m JOIN history_archives a ON a.id=m.archive WHERE m.event=?
        ORDER BY a.id DESC LIMIT 15 OFFSET ?""", (event, (page - 1) * 15)):
        print(f'Archive #{archive} | {first}-{last} | {path} | SHA-256 {checksum}')
