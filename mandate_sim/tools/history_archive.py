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

VERSION=1


def encode(value):
    return (json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode('utf-8')


def export(world, destination, first, last):
    if first<0 or last<first or last>world.year:
        raise ValueError('Choose a committed, nonnegative year range.')
    if world.db.in_transaction:
        raise ValueError('Finish the current transaction before exporting.')
    path=Path(destination).expanduser().resolve()
    identity=world.db.execute('SELECT world_id FROM world_identity WHERE singleton=1').fetchone()[0]
    digest=hashlib.sha256()
    created=False
    try:
        with world.db:
            world.db.execute('BEGIN IMMEDIATE')
            archive=world.db.execute("""INSERT INTO history_archives(path,first_year,last_year,schema_version,
                records,checksum,created_tick,world_id) VALUES(?,?,?,?,0,'',?,?)""",
                (str(path),first,last,VERSION,world.day_tick,identity)).lastrowid
            with path.open('xb') as raw:
                created=True
                with gzip.GzipFile(fileobj=raw,mode='wb',mtime=0) as out:
                    header=encode({'type':'header','version':VERSION,'world':identity,'first':first,'last':last})
                    out.write(header)
                    digest.update(header)
                    count=0
                    cursor=world.db.execute("""SELECT id,year,kind,person,detail FROM events
                        WHERE year BETWEEN ? AND ? ORDER BY year,id""",(first,last))
                    for event,year,kind,person,detail in cursor:
                        links=world.db.execute("""SELECT cause,relation FROM world_event_links
                            WHERE effect=? ORDER BY cause,relation""",(event,)).fetchall()
                        line=encode({'type':'event','id':event,'year':year,'kind':kind,
                                     'person':person,'detail':detail,'causes':links})
                        out.write(line)
                        digest.update(line)
                        world.db.execute('INSERT INTO history_archive_members VALUES(?,?)',(archive,event))
                        count+=1
                    checksum=digest.hexdigest()
                    out.write(encode({'type':'footer','records':count,'sha256':checksum}))
            world.db.execute('UPDATE history_archives SET records=?,checksum=? WHERE id=?',
                             (count,checksum,archive))
    except BaseException:
        if created:
            try:
                path.unlink()
            except OSError:
                pass
        raise
    print(f'Archived {count:,} events to {path} | SHA-256 {checksum}')


def read(path, event=None):
    digest=hashlib.sha256()
    count=0
    header=None
    footer=None
    match=None
    with gzip.open(Path(path).expanduser(),'rb') as source:
        for line in source:
            if footer is not None:
                raise ValueError('Unexpected data after archive footer.')
            item=json.loads(line)
            if not isinstance(item,dict):
                raise ValueError('Invalid archive record.')
            kind=item.get('type')
            if header is None:
                if kind!='header' or item.get('version')!=VERSION:
                    raise ValueError('Unsupported history archive.')
                header=item
                digest.update(line)
            elif kind=='event':
                digest.update(line)
                count+=1
                if event is not None and item.get('id')==event:
                    match=item
            elif kind=='footer':
                footer=item
            else:
                raise ValueError('Invalid archive record.')
    if not header or not footer or footer.get('records')!=count or footer.get('sha256')!=digest.hexdigest():
        raise ValueError('History archive checksum or record count mismatch.')
    return header,count,digest.hexdigest(),match


def inspect_file(path, event=None):
    header,count,checksum,match=read(path,event)
    print(f'Archive v{header["version"]} | world {header["world"]} | years {header["first"]}-{header["last"]}')
    print(f'{count:,} events | SHA-256 {checksum}')
    if event is not None:
        if match is None:
            print(f'Event #{event} is absent from this archive.')
        else:
            print(f'#{event} | {match["year"]} | {match["kind"]} | {match["detail"]}')
            for cause,relation in match['causes']:
                print(f'  Cause #{cause} | {relation}')


def inspect(db, event, page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    for archive,path,first,last,checksum in db.execute("""SELECT a.id,a.path,a.first_year,a.last_year,a.checksum
        FROM history_archive_members m JOIN history_archives a ON a.id=m.archive WHERE m.event=?
        ORDER BY a.id DESC LIMIT 15 OFFSET ?""",(event,(page-1)*15)):
        print(f'Archive #{archive} | {first}-{last} | {path} | SHA-256 {checksum}')
