"""Durable advisor requests processed outside world transactions."""

import hashlib
import json
import time

from mandate_sim.society import advisor_budget

SCHEMA = """
CREATE TABLE advisor_queue(
    fingerprint TEXT PRIMARY KEY REFERENCES advisor_requests(fingerprint),
    actor INTEGER NOT NULL REFERENCES people(id), target INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, context_hash TEXT NOT NULL, context TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending','processing','accepted','failed','expired')),
    claimed_at INTEGER, response TEXT, detail TEXT
);
CREATE INDEX advisor_pending ON advisor_queue(state,year,fingerprint);
CREATE INDEX advisor_context ON advisor_queue(actor,target,context_hash,state,year DESC);
"""


def serialize(context):
    """Serialize.

    Parameters: context.
    """
    return json.dumps(context, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(context):
    """Digest.

    Parameters: context.
    """
    return hashlib.sha256(serialize(context).encode('utf-8')).hexdigest()


def cached(db, actor, target, year, context):
    """Cached.

    Parameters: db, actor, target, year, context.
    """
    row = db.execute("""SELECT
        fingerprint,
        response
    FROM advisor_queue WHERE actor=? AND target=?
        AND context_hash=? AND state='accepted' AND year BETWEEN ? AND ?
        ORDER BY year DESC,fingerprint LIMIT 1""", (actor, target, digest(context), year - 2, year)).fetchone()
    return (row[0], json.loads(row[1])) if row else (None, None)


def enqueue(db, fingerprint, actor, target, year, context):
    """Enqueue.

    Parameters: db, fingerprint, actor, target, year, context.
    """
    if not advisor_budget.reserve(db, fingerprint, actor, year):
        return False
    db.execute("INSERT INTO advisor_queue VALUES(?,?,?,?,?,?,'pending',NULL,NULL,NULL)",
               (fingerprint, actor, target, year, digest(context), serialize(context)))
    return True


def process(db, provider, limit=1):
    """Process.

    Parameters: db, provider, limit.
    """
    if db.in_transaction:
        raise ValueError('Advisor work must run outside world transactions.')
    if not 1 <= limit <= 100:
        raise ValueError('Choose 1 to 100 requests.')
    if provider is None:
        return 0
    from mandate_sim.society import decision_broker

    completed = 0
    for _ in range(limit):
        with db:
            db.execute('BEGIN IMMEDIATE')
            now = int(time.time())
            abandoned = db.execute("""SELECT fingerprint FROM advisor_queue
                WHERE state='processing' AND claimed_at<?""", (now - 60,)).fetchall()
            for fingerprint, in abandoned:
                db.execute("UPDATE advisor_queue SET state='failed',detail='worker interrupted' WHERE fingerprint=?",
                           (fingerprint,))
                advisor_budget.finish(db, fingerprint, False)
            year = int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
            expired = db.execute("""SELECT fingerprint FROM advisor_queue WHERE state='pending' AND year<?""",
                                 (year - 2,)).fetchall()
            for fingerprint, in expired:
                db.execute("UPDATE advisor_queue SET state='expired',detail='request expired' WHERE fingerprint=?",
                           (fingerprint,))
                advisor_budget.finish(db, fingerprint, False)
            row = db.execute("""SELECT
                fingerprint,
                context
            FROM advisor_queue WHERE state='pending'
                ORDER BY year,fingerprint LIMIT 1""").fetchone()
            if not row:
                break
            fingerprint, raw = row
            db.execute("UPDATE advisor_queue SET state='processing',claimed_at=? WHERE fingerprint=?",
                       (now, fingerprint))
        response = None
        try:
            context = json.loads(raw)
            response = decision_broker.validate(provider(context), context['scores'])
            detail = 'accepted'
        except Exception:
            detail = 'provider unavailable or invalid'
        with db:
            db.execute('BEGIN IMMEDIATE')
            state = 'accepted' if response is not None else 'failed'
            changed = db.execute("""UPDATE advisor_queue SET state=?,response=?,detail=?
                WHERE fingerprint=? AND state='processing'""",
                                 (state, serialize(response) if response is not None else None, detail, fingerprint)).rowcount
            if changed:
                advisor_budget.finish(db, fingerprint, response is not None)
        completed += 1
    return completed


def inspect(db):
    """Inspect.

    Parameters: db.
    """
    for state, count in db.execute('SELECT state,count(*) FROM advisor_queue GROUP BY state ORDER BY state'):
        print(f'{state}: {count}')
