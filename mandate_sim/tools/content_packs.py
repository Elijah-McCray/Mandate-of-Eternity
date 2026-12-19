"""Unified data-only content pack registry with manifest validation and SHA-256 hashes."""

import hashlib
import json
from pathlib import Path

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE registered_packs(
    pack_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    family TEXT NOT NULL CHECK(family IN (
        'festivals','hospitality','realms','laws','professions','species','culture'
    )),
    schema_version INTEGER NOT NULL CHECK(schema_version>=1),
    content_hash TEXT NOT NULL,
    loaded_year INTEGER NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
    source_path TEXT NOT NULL,
    summary TEXT NOT NULL
);
CREATE TABLE pack_dependencies(
    pack_id TEXT NOT NULL REFERENCES registered_packs(pack_id),
    required_pack TEXT NOT NULL,
    relation TEXT NOT NULL CHECK(relation IN ('requires','conflicts')),
    PRIMARY KEY(pack_id,required_pack,relation)
);
CREATE TABLE pack_audit_log(
    id INTEGER PRIMARY KEY,
    pack_id TEXT NOT NULL REFERENCES registered_packs(pack_id),
    year INTEGER NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('loaded','updated','enabled','disabled')),
    detail TEXT NOT NULL
);
CREATE INDEX pack_audit_by_pack ON pack_audit_log(pack_id,year DESC,id DESC);
"""

ALLOWED_FAMILIES = frozenset({'festivals', 'hospitality', 'realms',
                             'laws', 'professions', 'species', 'culture'})
MAX_PACK_BYTES = 512 * 1024


def validate_manifest(raw_bytes):
    """Validate manifest.

    Parameters: raw_bytes.
    """
    if len(raw_bytes) > MAX_PACK_BYTES:
        raise ValueError(f'Content pack exceeds {MAX_PACK_BYTES} bytes limit.')
    try:
        data = json.loads(raw_bytes.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f'Invalid UTF-8 JSON content pack: {exc}') from exc
    if not isinstance(data, dict):
        raise ValueError('Content pack root must be a JSON object.')
    manifest = data.get('manifest', data)
    if not isinstance(manifest, dict):
        raise ValueError('Pack manifest must be a JSON object.')
    pack_id = str(manifest.get('pack_id', '')).strip()
    name = str(manifest.get('name', '')).strip()
    version = str(manifest.get('version', '1.0')).strip()
    family = str(manifest.get('family', '')).strip().lower()
    schema_version = int(manifest.get('schema_version', 1))
    if not pack_id or len(pack_id) > 64 or not all(c.isalnum() or c in '-_.' for c in pack_id):
        raise ValueError(
            'Invalid pack_id; use 1-64 alphanumeric, dash, underscore, or dot characters.')
    if not name or len(name) > 120:
        raise ValueError('Pack name must be 1-120 characters.')
    if family not in ALLOWED_FAMILIES:
        raise ValueError(
            f'Unsupported pack family "{family}". Allowed: {", ".join(sorted(ALLOWED_FAMILIES))}.')
    if schema_version < 1 or schema_version > 10:
        raise ValueError('Unsupported pack schema_version.')
    requires = [str(x).strip() for x in manifest.get('requires', ()) if str(x).strip()]
    conflicts = [str(x).strip() for x in manifest.get('conflicts', ()) if str(x).strip()]
    if pack_id in requires or pack_id in conflicts:
        raise ValueError('Pack cannot require or conflict with itself.')
    entries = data.get('entries', [])
    if not isinstance(entries, list):
        raise ValueError('Pack entries must be a JSON list.')
    digest = hashlib.sha256(raw_bytes).hexdigest()
    return {
        'pack_id': pack_id,
        'name': name,
        'version': version,
        'family': family,
        'schema_version': schema_version,
        'requires': requires,
        'conflicts': conflicts,
        'entry_count': len(entries),
        'content_hash': digest,
    }


def load(world, path_str):
    """Load.

    Parameters: world, path_str.
    """
    path = Path(path_str)
    if not path.is_file():
        raise ValueError(f'Content pack file not found: {path_str}')
    info = validate_manifest(path.read_bytes())
    db = world.db
    with db:
        db.execute('BEGIN IMMEDIATE')
        for req in info['requires']:
            row = db.execute(
                'SELECT enabled FROM registered_packs WHERE pack_id=?', (req,)).fetchone()
            if not row or not row[0]:
                raise ValueError(f"Missing required enabled dependency pack '{req}'.")
        for conf in info['conflicts']:
            row = db.execute('SELECT enabled FROM registered_packs WHERE pack_id=?',
                             (conf,)).fetchone()
            if row and row[0]:
                raise ValueError(f"Conflicts with enabled pack '{conf}'.")
        existing = db.execute(
            'SELECT content_hash FROM registered_packs WHERE pack_id=?', (info['pack_id'],)).fetchone()
        summary = f"{info['entry_count']} entries ({info['family']})"
        if existing:
            db.execute(
                '''UPDATE registered_packs SET name=?,version=?,family=?,schema_version=?,
                content_hash=?,loaded_year=?,source_path=?,summary=? WHERE pack_id=?''',
                (info['name'], info['version'], info['family'], info['schema_version'],
                 info['content_hash'], world.year, str(path), summary, info['pack_id']),
            )
            action = 'updated'
        else:
            db.execute(
                '''INSERT INTO registered_packs
                (pack_id,name,version,family,schema_version,content_hash,loaded_year,enabled,source_path,summary)
                VALUES(?,?,?,?,?,?,?,1,?,?)''',
                (info['pack_id'], info['name'], info['version'], info['family'],
                 info['schema_version'], info['content_hash'], world.year, str(path), summary),
            )
            action = 'loaded'
        db.execute('DELETE FROM pack_dependencies WHERE pack_id=?', (info['pack_id'],))
        for req in info['requires']:
            db.execute('INSERT INTO pack_dependencies VALUES(?,?,?)',
                       (info['pack_id'], req, 'requires'))
        for conf in info['conflicts']:
            db.execute('INSERT INTO pack_dependencies VALUES(?,?,?)',
                       (info['pack_id'], conf, 'conflicts'))
        db.execute(
            'INSERT INTO pack_audit_log(pack_id,year,action,detail) VALUES(?,?,?,?)',
            (info['pack_id'], world.year, action, f"sha256={info['content_hash'][:16]} {summary}"),
        )
        record(db, world.year, 'content_pack_registered', None,
               f"{action} pack {info['pack_id']} v{info['version']} ({info['content_hash'][:12]})")
    print(f"Pack {info['pack_id']} v{info['version']} {action} (sha256 {info['content_hash'][:12]}).")


def set_enabled(world, pack_id, enabled):
    """Set enabled.

    Parameters: world, pack_id, enabled.
    """
    if enabled not in (0, 1):
        raise ValueError('Use 0 to disable or 1 to enable.')
    db = world.db
    with db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT enabled FROM registered_packs WHERE pack_id=?',
                         (pack_id,)).fetchone()
        if not row:
            raise ValueError(f'Unknown content pack: {pack_id}')
        if enabled == 0:
            dependents = db.execute(
                '''SELECT d.pack_id FROM pack_dependencies d
                JOIN registered_packs p ON p.pack_id=d.pack_id
                WHERE d.required_pack=? AND d.relation='requires' AND p.enabled=1''',
                (pack_id,),
            ).fetchall()
            if dependents:
                raise ValueError('Disable dependent packs first: ' +
                                 ', '.join(r[0] for r in dependents))
        db.execute('UPDATE registered_packs SET enabled=? WHERE pack_id=?', (enabled, pack_id))
        act = 'enabled' if enabled else 'disabled'
        db.execute(
            'INSERT INTO pack_audit_log(pack_id,year,action,detail) VALUES(?,?,?,?)',
            (pack_id, world.year, act, f'operator set enabled={enabled}'),
        )
    print(f'Content pack {pack_id} {act}.')


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for pid, name, ver, fam, en, yr, h, summ in page_rows(
        db,
        '''SELECT pack_id,name,version,family,enabled,loaded_year,content_hash,summary
        FROM registered_packs ORDER BY family,pack_id''',
        (),
        page,
    ):
        state = 'enabled' if en else 'disabled'
        print(
            f'  {pid} v{ver} [{state}] ({fam}) | {name} | loaded yr {yr} | sha256 {h[:12]} | {summ}')
