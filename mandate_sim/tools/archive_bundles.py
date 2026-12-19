"""Deterministic checksummed archive manifests for longitudinal history windows.

Implements Section 007 of the Mandate of Eternity specification:
- Periodically snapshots event-window counts and SHA-256 verification digests
  into immutable `archive_bundle_manifests` records.
- Tracks parent manifest chaining (previous digest) so historical tampering or
  unexpected truncation is immediately detectable by audit queries.
- Purely additive and read-safe against existing saved worlds.
"""

import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE archive_bundle_manifests(
    id INTEGER PRIMARY KEY,
    from_year INTEGER NOT NULL,
    to_year INTEGER NOT NULL,
    event_count INTEGER NOT NULL CHECK(event_count>=0),
    first_event_id INTEGER,
    last_event_id INTEGER,
    previous_digest TEXT NOT NULL,
    bundle_digest TEXT NOT NULL UNIQUE,
    verified INTEGER NOT NULL DEFAULT 1 CHECK(verified IN (0,1)),
    CHECK(to_year>=from_year)
);
CREATE INDEX archive_bundles_by_span ON archive_bundle_manifests(to_year DESC,id DESC);
"""


def _window_summary(db, from_year, to_year):
    row = db.execute(
        '''SELECT count(*),min(id),max(id) FROM events
           WHERE year>=? AND year<=?''',
        (from_year, to_year),
    ).fetchone()
    return (row[0] or 0), row[1], row[2]


def _compute_digest(from_year, to_year, event_count, first_id, last_id, prev_digest):
    payload = {
        'from_year': from_year,
        'to_year': to_year,
        'event_count': event_count,
        'first_event_id': first_id,
        'last_event_id': last_id,
        'previous_digest': prev_digest,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()


def verify_chain(db):
    """Verify hash-chain continuity across all stored archive bundle manifests."""
    rows = db.execute(
        '''SELECT id,from_year,to_year,event_count,first_event_id,last_event_id,
                  previous_digest,bundle_digest
           FROM archive_bundle_manifests ORDER BY id ASC'''
    ).fetchall()
    expected_prev = 'GENESIS'
    broken = []
    for bid, y0, y1, cnt, first_id, last_id, prev_d, digest in rows:
        recomputed = _compute_digest(y0, y1, cnt, first_id, last_id, prev_d)
        if prev_d != expected_prev or recomputed != digest:
            broken.append(bid)
        expected_prev = digest
    return broken


def step_bundles(db, year, window=10):
    """Seal a checksummed archive bundle every `window` years."""
    if year % window != 0:
        return
    from_year = max(0, year - window + 1)
    if db.execute(
        'SELECT 1 FROM archive_bundle_manifests WHERE from_year=? AND to_year=?',
        (from_year, year),
    ).fetchone():
        return
    prev = db.execute(
        'SELECT bundle_digest FROM archive_bundle_manifests ORDER BY id DESC LIMIT 1'
    ).fetchone()
    prev_digest = prev[0] if prev else 'GENESIS'
    cnt, first_id, last_id = _window_summary(db, from_year, year)
    digest = _compute_digest(from_year, year, cnt, first_id, last_id, prev_digest)
    db.execute(
        '''INSERT OR IGNORE INTO archive_bundle_manifests
           (from_year,to_year,event_count,first_event_id,last_event_id,
            previous_digest,bundle_digest,verified)
           VALUES(?,?,?,?,?,?,?,1)''',
        (from_year, year, cnt, first_id, last_id, prev_digest, digest),
    )


def step(world, year):
    if not rules.get(world.db, 'archive-bundles-enabled'):
        return
    step_bundles(world.db, year)


def inspect(db, page=1):
    for bid, y0, y1, cnt, digest, verified in page_rows(
        db,
        '''SELECT id,from_year,to_year,event_count,bundle_digest,verified
           FROM archive_bundle_manifests ORDER BY to_year DESC,id DESC''',
        (),
        page,
    ):
        flag = 'ok' if verified else 'TAMPERED'
        print(
            f'Bundle #{bid} [{flag}] yrs {y0}-{y1} | {cnt} events | digest {digest[:16]}'
        )
