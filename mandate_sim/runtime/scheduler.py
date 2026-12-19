"""Persistent, deterministic event scheduling for world-level state changes.

Events live in the save database so a save can be closed and resumed without
losing future work. Callers own the surrounding transaction; all operations in
this module use the provided connection and therefore commit atomically with
the simulation phase that schedules or handles them.
"""
from __future__ import annotations

import json
from contextvars import ContextVar
import sqlite3
from dataclasses import dataclass
from itertools import islice
from typing import Any, Callable, Iterable

DAYS_PER_YEAR = 365
MAX_TICK = (1 << 63) - 1
MAX_ATTEMPTS = 4
MAX_CHAIN = 32
MAX_CHILDREN = 256
_current = ContextVar('dispatch_context', default=None)

CAUSAL_SCHEMA = """
CREATE TABLE event_causes(
    event INTEGER PRIMARY KEY REFERENCES scheduled_events(id),
    parent INTEGER NOT NULL REFERENCES scheduled_events(id),
    requested_tick INTEGER NOT NULL,
    depth INTEGER NOT NULL CHECK(depth>=0),
    reason TEXT NOT NULL,
    CHECK(event<>parent)
);
CREATE INDEX event_children ON event_causes(parent,event);
CREATE TABLE event_failures(
    event INTEGER NOT NULL REFERENCES scheduled_events(id),
    attempt INTEGER NOT NULL,
    tick INTEGER NOT NULL,
    error TEXT NOT NULL,
    PRIMARY KEY(event,attempt)
);
"""


INTERVENTION_SCHEMA = """
CREATE TABLE schedule_interventions(
    id INTEGER PRIMARY KEY, tick INTEGER NOT NULL CHECK(tick>=0),
    event INTEGER NOT NULL REFERENCES scheduled_events(id),
    action TEXT NOT NULL, prior TEXT NOT NULL, current TEXT NOT NULL,
    attempt INTEGER NOT NULL CHECK(attempt>=0), due_tick INTEGER NOT NULL
);
CREATE INDEX schedule_intervention_event ON schedule_interventions(event,id DESC);
"""


def intervention(db, identity, action, prior):
    """Intervention.

    Parameters: db, identity, action, prior.
    """
    changed = db.execute("""INSERT INTO schedule_interventions(tick,event,action,prior,current,attempt,due_tick)
        SELECT ?,id,?,?,state,attempts,due_tick FROM scheduled_events WHERE id=?""",
                         (frontier(db), action, prior, identity)).rowcount
    if not changed:
        raise ValueError('Schedule intervention target missing')


def inspect_interventions(db, page=1):
    """Inspect interventions.

    Parameters: db, page.
    """
    from mandate_sim.runtime.registry import page_rows
    for identity, tick, event, kind, action, prior, current, attempt, due in page_rows(db, """
        SELECT i.id,i.tick,i.event,e.kind,i.action,i.prior,i.current,i.attempt,i.due_tick
        FROM schedule_interventions i JOIN scheduled_events e ON e.id=i.event
        ORDER BY i.id DESC""", (), page):
        print(f'Change #{identity} at tick {tick} | {action} | event #{event} {kind} due {due}'
              f' | {prior} to {current} | attempts {attempt}')


def checked_tick(value):
    """Checked tick.

    Parameters: value.
    """
    if type(value) is not int or not 0 <= value <= MAX_TICK:
        raise ValueError('Time outside signed 64-bit world clock')
    return value


def frontier(db):
    """Frontier.

    Parameters: db.
    """
    row = db.execute("SELECT value FROM meta WHERE key='day_tick'").fetchone()
    return int(row[0]) if row else 0


def causal_time(db, due, created, phase):
    """Causal time.

    Parameters: db, due, created, phase.
    """
    checked_tick(due)
    checked_tick(created)
    if due < created:
        raise ValueError('Deadline precedes creation')
    context = _current.get()
    if context is None or context[0] is not db:
        if due < frontier(db):
            raise ValueError('Cannot schedule in a committed interval')
        return due, created, None
    _, parent, depth, children = context
    if children >= MAX_CHILDREN:
        raise ValueError('Child event budget exhausted')
    if due < parent.due_tick:
        raise ValueError('Consequence cannot precede its cause')
    _current.set((db, parent, depth, children + 1))
    reason = 'consequence'
    if due == parent.due_tick:
        if phase <= parent.phase:
            due = checked_tick(due + 1)
            reason = 'phase deferred'
        elif depth >= MAX_CHAIN:
            due = checked_tick(due + 1)
            reason = 'cascade deferred'
    next_depth = depth + 1 if due == parent.due_tick else 0
    return due, max(created, parent.due_tick), (parent.id, next_depth, reason)


def invoke(db, event, handler):
    """Invoke.

    Parameters: db, event, handler.
    """
    row = db.execute('SELECT depth FROM event_causes WHERE event=?', (event.id,)).fetchone()
    token = _current.set((db, event, row[0] if row else 0, 0))
    try:
        handler(db, event)
        _complete_series(db, event)
    finally:
        _current.reset(token)


SCHEMA = """
CREATE TABLE scheduled_events(
    id INTEGER PRIMARY KEY,
    due_tick INTEGER NOT NULL CHECK(due_tick>=0),
    phase INTEGER NOT NULL DEFAULT 0,
    kind TEXT NOT NULL,
    subject_type TEXT,
    subject_id INTEGER,
    payload TEXT NOT NULL DEFAULT '{}',
    dedupe_key TEXT,
    state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','processed','cancelled','failed')),
    created_tick INTEGER NOT NULL DEFAULT 0,
    processed_tick INTEGER,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT
);
CREATE UNIQUE INDEX scheduled_event_dedupe ON scheduled_events(dedupe_key)
    WHERE dedupe_key IS NOT NULL AND state='pending';
CREATE INDEX scheduled_event_due ON scheduled_events(state,due_tick,phase,id);
CREATE INDEX scheduled_event_subject ON scheduled_events(subject_type,subject_id,state,due_tick);
CREATE TABLE scheduler_runs(
    id INTEGER PRIMARY KEY,
    from_tick INTEGER NOT NULL,
    through_tick INTEGER NOT NULL,
    processed INTEGER NOT NULL,
    failed INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK(through_tick>=from_tick)
);
"""

RECURRING_SCHEMA = """
CREATE TABLE event_series(
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    interval_ticks INTEGER NOT NULL CHECK(interval_ticks>0),
    next_due_tick INTEGER NOT NULL CHECK(next_due_tick>=0),
    remaining_count INTEGER CHECK(remaining_count IS NULL OR remaining_count>=0),
    phase INTEGER NOT NULL DEFAULT 0,
    subject_type TEXT,
    subject_id INTEGER,
    payload TEXT NOT NULL DEFAULT '{}',
    dedupe_key TEXT,
    state TEXT NOT NULL DEFAULT 'active' CHECK(state IN ('active','completed','cancelled')),
    created_tick INTEGER NOT NULL DEFAULT 0,
    completed_occurrences INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX event_series_dedupe ON event_series(dedupe_key)
    WHERE dedupe_key IS NOT NULL AND state='active';
CREATE INDEX event_series_state ON event_series(state,next_due_tick,id);
"""


@dataclass(frozen=True)
class ScheduledEvent:
    """Scheduled event data and behavior."""
    id: int
    due_tick: int
    phase: int
    kind: str
    subject_type: str | None
    subject_id: int | None
    payload: dict[str, Any]
    attempts: int
    series_id: int | None = None


Handler = Callable[[sqlite3.Connection, ScheduledEvent], None]


def year_tick(year: int, day: int = 0) -> int:
    """Convert an integer world year and day-of-year to an absolute tick."""
    if year < 0 or not 0 <= day < DAYS_PER_YEAR:
        raise ValueError("World time must use a nonnegative year and day 0-364.")
    return checked_tick(year * DAYS_PER_YEAR + day)


def install_recurring(db: sqlite3.Connection) -> None:
    """Add recurring-event support to saves created by earlier scheduler builds."""
    columns = {row[1] for row in db.execute("PRAGMA table_info(scheduled_events)")}
    if "series_id" not in columns:
        db.execute("ALTER TABLE scheduled_events ADD COLUMN series_id INTEGER REFERENCES event_series(id)")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS scheduled_series_occurrence
        ON scheduled_events(series_id,due_tick)
        WHERE series_id IS NOT NULL AND state IN ('pending','failed')""")


def _payload(value: dict[str, Any] | None) -> str:
    """Payload.

    Parameters: value.
    """
    return json.dumps(value or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def schedule(
    db: sqlite3.Connection,
    *,
    due_tick: int,
    kind: str,
    payload: dict[str, Any] | None = None,
    phase: int = 0,
    subject_type: str | None = None,
    subject_id: int | None = None,
    dedupe_key: str | None = None,
    created_tick: int = 0,
    series_id: int | None = None,
) -> int:
    """Persist an event and return its id; a pending dedupe key is idempotent."""
    if due_tick < 0 or created_tick < 0:
        raise ValueError("Scheduled ticks must be nonnegative.")
    if not kind or not kind.strip():
        raise ValueError("Scheduled events require a kind.")
    if dedupe_key is not None:
        row = db.execute(
            "SELECT id FROM scheduled_events WHERE dedupe_key=? AND state='pending'",
            (dedupe_key,),
        ).fetchone()
        if row:
            return int(row[0])
    requested = due_tick
    due_tick, created_tick, cause = causal_time(db, due_tick, created_tick, phase)
    cur = db.execute(
        """INSERT OR IGNORE INTO scheduled_events
        (due_tick,phase,kind,subject_type,subject_id,payload,dedupe_key,created_tick,series_id)
        VALUES(?,?,?,?,?,?,?,?,?)""",
        (due_tick, phase, kind, subject_type, subject_id,
         _payload(payload), dedupe_key, created_tick, series_id),
    )
    if cur.rowcount:
        if cause:
            parent, depth, reason = cause
            db.execute('INSERT INTO event_causes VALUES(?,?,?,?,?)',
                       (cur.lastrowid, parent, requested, depth, reason))
        return int(cur.lastrowid)
    if dedupe_key is not None:
        row = db.execute(
            "SELECT id FROM scheduled_events WHERE dedupe_key=? AND state='pending'", (dedupe_key,)).fetchone()
        if row:
            return int(row[0])
    raise sqlite3.IntegrityError('Could not persist scheduled event.')


def schedule_recurring(
    db: sqlite3.Connection,
    *,
    first_tick: int,
    interval_ticks: int,
    kind: str,
    payload: dict[str, Any] | None = None,
    occurrences: int | None = None,
    phase: int = 0,
    subject_type: str | None = None,
    subject_id: int | None = None,
    dedupe_key: str | None = None,
    created_tick: int = 0,
) -> int:
    """Create a durable recurring series; ``None`` occurrences means ongoing."""
    if first_tick < 0 or created_tick < 0 or interval_ticks < 1:
        raise ValueError("Recurring events need nonnegative ticks and a positive interval.")
    if occurrences is not None and occurrences < 1:
        raise ValueError("A finite recurring series needs at least one occurrence.")
    if not kind or not kind.strip():
        raise ValueError("Recurring events require a kind.")
    if dedupe_key is not None:
        existing = db.execute(
            "SELECT id FROM event_series WHERE dedupe_key=? AND state='active'", (dedupe_key,)).fetchone()
        if existing:
            return int(existing[0])
    checked_tick(interval_ticks)
    if occurrences is not None:
        checked_tick(first_tick + (occurrences - 1) * interval_ticks)
    if first_tick < max(created_tick, frontier(db)):
        raise ValueError('Series starts in the past')
    encoded = _payload(payload)
    cur = db.execute(
        """INSERT INTO event_series
        (kind,interval_ticks,next_due_tick,remaining_count,phase,subject_type,subject_id,payload,dedupe_key,created_tick)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (kind, interval_ticks, first_tick, occurrences, phase,
         subject_type, subject_id, encoded, dedupe_key, created_tick),
    )
    series_id = int(cur.lastrowid)
    schedule(
        db, due_tick=first_tick, kind=kind, payload=payload, phase=phase, subject_type=subject_type,
        subject_id=subject_id, dedupe_key=f"series:{series_id}:tick:{first_tick}", created_tick=created_tick,
        series_id=series_id,
    )
    return series_id


def cancel_series(db: sqlite3.Connection, series_id: int) -> bool:
    """Stop future occurrences while retaining the series and event audit rows."""
    changed = db.execute(
        "UPDATE event_series SET state='cancelled' WHERE id=? AND state='active'", (series_id,)).rowcount
    db.execute("UPDATE scheduled_events SET state='cancelled' WHERE series_id=? AND state IN ('pending','failed')", (series_id,))
    return changed == 1


def _complete_series(db: sqlite3.Connection, event: ScheduledEvent) -> None:
    """Complete series.

    Parameters: db, event.
    """
    if event.series_id is None:
        return
    series = db.execute(
        """SELECT
            kind,
            interval_ticks,
            remaining_count,
            phase,
            subject_type,
            subject_id,
            payload,
            state
        FROM event_series WHERE id=?""",
        (event.series_id,),
    ).fetchone()
    if series is None or series[7] != 'active':
        return
    kind, interval, remaining, phase, subject_type, subject_id, encoded, _ = series
    completed = db.execute(
        "SELECT completed_occurrences FROM event_series WHERE id=?", (event.series_id,)).fetchone()[0] + 1
    if remaining is not None and remaining <= 1:
        db.execute(
            "UPDATE event_series SET state='completed',remaining_count=0,completed_occurrences=? WHERE id=?",
            (completed, event.series_id),
        )
        return
    next_tick = checked_tick(event.due_tick + int(interval))
    next_remaining = None if remaining is None else int(remaining) - 1
    db.execute(
        "UPDATE event_series SET next_due_tick=?,remaining_count=?,completed_occurrences=? WHERE id=?",
        (next_tick, next_remaining, completed, event.series_id),
    )
    schedule(
        db, due_tick=next_tick, kind=kind, payload=json.loads(encoded), phase=phase,
        subject_type=subject_type, subject_id=subject_id,
        dedupe_key=f"series:{event.series_id}:tick:{next_tick}", created_tick=event.due_tick, series_id=event.series_id,
    )


def schedule_natural_deaths(
    db: sqlite3.Connection,
    people: Iterable[tuple[int, int]],
    created_tick: int,
    *,
    batch_size: int = 4096,
) -> int:
    """Bulk schedule lifespan deadlines without materializing a full census."""
    if batch_size < 1:
        raise ValueError("Scheduler batch size must be positive.")
    source = iter(people)
    inserted = 0
    sql = """INSERT OR IGNORE INTO scheduled_events
        (due_tick,phase,kind,subject_type,subject_id,payload,dedupe_key,created_tick)
        VALUES(?,?,?,?,?,?,?,?)"""
    while True:
        batch = list(islice(source, batch_size))
        if not batch:
            break
        rows = []
        for person_id, due_year in batch:
            person_id = int(person_id)
            deadline = int(due_year) * DAYS_PER_YEAR
            rows.append((
                max(created_tick, deadline), 0, "natural_death", "person", person_id,
                _payload({"person_id": person_id, "lifespan_deadline": deadline}),
                f"natural-death:{person_id}:{deadline}", created_tick,
            ))
        before = db.total_changes
        db.executemany(sql, rows)
        inserted += db.total_changes - before
    return inserted


def cancel(db: sqlite3.Connection, event_id: int) -> bool:
    """Cancel a pending event or its complete series without erasing history."""
    row = db.execute(
        "SELECT series_id FROM scheduled_events WHERE id=? AND state IN ('pending','failed')", (event_id,)).fetchone()
    if row is None:
        return False
    if row[0] is not None:
        return cancel_series(db, int(row[0]))
    return db.execute(
        "UPDATE scheduled_events SET state='cancelled' WHERE id=? AND state IN ('pending','failed')",
        (event_id,),
    ).rowcount == 1


def retry_failed(db: sqlite3.Connection, event_id: int | None = None) -> int:
    """Return failed events to the queue after an operator has reviewed them."""
    if event_id is None:
        rows = db.execute(
            "SELECT id,dedupe_key FROM scheduled_events WHERE state='failed' ORDER BY due_tick,phase,id").fetchall()
    else:
        rows = db.execute(
            "SELECT id,dedupe_key FROM scheduled_events WHERE id=? AND state='failed'", (event_id,)).fetchall()
    retried = 0
    for current_id, key in rows:
        attempts, kind = db.execute('SELECT attempts,kind FROM scheduled_events WHERE id=?',
                                    (current_id,)).fetchone()
        if attempts >= MAX_ATTEMPTS or kind == 'work_due':
            continue
        if key is not None and db.execute("SELECT 1 FROM scheduled_events WHERE dedupe_key=? AND state='pending'", (key,)).fetchone():
            continue
        changed = db.execute(
            "UPDATE scheduled_events SET state='pending',last_error=NULL WHERE id=? AND state='failed'", (
                current_id,)
        ).rowcount
        if changed:
            intervention(db, current_id, 'operator retry', 'failed')
            retried += 1
    return retried


def cancel_subject(
    db: sqlite3.Connection, subject_type: str, subject_id: int, *, kind: str | None = None
) -> int:
    """Cancel all matching future work for an entity, optionally by event kind."""
    sql = "UPDATE scheduled_events SET state='cancelled' WHERE state IN ('pending','failed') AND subject_type=? AND subject_id=?"
    values: tuple[Any, ...] = (subject_type, subject_id)
    if kind is not None:
        sql += " AND kind=?"
        values += (kind,)
    cancelled = db.execute(sql, values).rowcount
    series_sql = "UPDATE event_series SET state='cancelled' WHERE state='active' AND subject_type=? AND subject_id=?"
    series_values: tuple[Any, ...] = (subject_type, subject_id)
    if kind is not None:
        series_sql += " AND kind=?"
        series_values += (kind,)
    db.execute(series_sql, series_values)
    return cancelled


def pending(
    db: sqlite3.Connection,
    *,
    through_tick: int | None = None,
    kind: str | None = None,
    subject_type: str | None = None,
    subject_id: int | None = None,
    limit: int = 100,
) -> list[ScheduledEvent]:
    """Read a stable page of pending events for observers and administration."""
    if limit < 1:
        raise ValueError("Event page size must be positive.")
    clauses = ["state='pending'"]
    values: list[Any] = []
    if through_tick is not None:
        clauses.append("due_tick<=?")
        values.append(through_tick)
    if kind is not None:
        clauses.append("kind=?")
        values.append(kind)
    if subject_type is not None:
        clauses.append("subject_type=?")
        values.append(subject_type)
    if subject_id is not None:
        clauses.append("subject_id=?")
        values.append(subject_id)
    values.append(limit)
    rows = db.execute(
        "SELECT id,due_tick,phase,kind,subject_type,subject_id,payload,attempts,series_id "
        "FROM scheduled_events WHERE " + " AND ".join(clauses) +
        " ORDER BY due_tick,phase,id LIMIT ?",
        values,
    )
    return [ScheduledEvent(r[0], r[1], r[2], r[3], r[4], r[5], json.loads(r[6]), r[7], r[8]) for r in rows]


def dispatch(
    db: sqlite3.Connection,
    *,
    through_tick: int,
    handlers: dict[str, Handler],
    limit: int = 100_000,
) -> tuple[int, int]:
    """Run due handlers in deterministic order and persist each outcome.

    A handler exception rolls back that event's state changes, records the
    failure, and leaves it available for explicit retry. The enclosing caller can decide whether to commit or roll back the
    whole phase. Dispatch is bounded to prevent malformed recurring work from
    monopolizing a simulation turn.
    """
    if through_tick < 0 or limit < 1:
        raise ValueError("Dispatch requires a nonnegative tick and positive limit.")
    processed = failed = 0
    while processed + failed < limit:
        row = db.execute(
            """SELECT
                id,
                due_tick,
                phase,
                kind,
                subject_type,
                subject_id,
                payload,
                attempts,
                series_id
            FROM scheduled_events WHERE state='pending' AND due_tick<=?
            ORDER BY due_tick,phase,id LIMIT 1""",
            (through_tick,),
        ).fetchone()
        if row is None:
            break
        event = ScheduledEvent(row[0], row[1], row[2], row[3], row[4],
                               row[5], json.loads(row[6]), row[7], row[8])
        handler = handlers.get(event.kind)
        savepoint = f"scheduled_event_{event.id}"
        try:
            db.execute(f"SAVEPOINT {savepoint}")
            if handler is None:
                raise LookupError(f"No handler registered for scheduled event kind {event.kind!r}.")
            invoke(db, event, handler)
            db.execute(
                "UPDATE scheduled_events SET state='processed',processed_tick=?,attempts=attempts+1,last_error=NULL WHERE id=? AND state='pending'",
                (through_tick, event.id),
            )
            db.execute(f"RELEASE SAVEPOINT {savepoint}")
            processed += 1
        except Exception as error:
            db.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
            db.execute(f"RELEASE SAVEPOINT {savepoint}")
            db.execute(
                "UPDATE scheduled_events SET state='failed',attempts=attempts+1,last_error=? WHERE id=? AND state='pending'",
                (f"{type(error).__name__}: {error}"[:1000], event.id),
            )
            db.execute('INSERT INTO event_failures VALUES(?,?,?,?)',
                       (event.id, event.attempts + 1, through_tick, f'{type(error).__name__}: {error}'[:1000]))
            failed += 1
            # Failed events remain visible for review and explicit retry.
    return processed, failed


def record_run(db: sqlite3.Connection, from_tick: int, through_tick: int, processed: int, failed: int = 0) -> int:
    """Record run.

    Parameters: db, from_tick, through_tick, processed, failed.
    """
    cur = db.execute(
        "INSERT INTO scheduler_runs(from_tick,through_tick,processed,failed) VALUES(?,?,?,?)",
        (from_tick, through_tick, processed, failed),
    )
    return int(cur.lastrowid)


def summary(db: sqlite3.Connection) -> dict[str, int]:
    """Return event counts grouped by lifecycle state."""
    result = {"pending": 0, "processed": 0, "cancelled": 0, "failed": 0}
    result.update({state: int(count) for state, count in db.execute(
        "SELECT state,count(*) FROM scheduled_events GROUP BY state"
    )})
    result["failed_attempts"] = int(db.execute(
        "SELECT coalesce(sum(attempts),0) FROM scheduled_events WHERE state='failed'"
    ).fetchone()[0])
    result.update({f"series_{state}": int(count) for state, count in db.execute(
        "SELECT state,count(*) FROM event_series GROUP BY state"
    )})
    return result


def backfill_natural_deaths(db: sqlite3.Connection, current_tick: int) -> int:
    """Schedule each living person once using their stored birth and lifespan."""
    rows = db.execute(
        "SELECT id,(birth+lifespan)*? FROM people WHERE death IS NULL ORDER BY id",
        (DAYS_PER_YEAR,),
    )
    return schedule_natural_deaths(db, ((person_id, int(due_tick) // DAYS_PER_YEAR) for person_id, due_tick in rows), current_tick)


def reconcile_natural_deaths(db: sqlite3.Connection, current_tick: int) -> dict[str, int]:
    """Repair the persisted lifespan queue against authoritative person state.

    Stale work is cancelled instead of deleted, preserving an audit trail. A
    single pending or failed event is retained for each living person when its
    deadline matches; missing and duplicate work is repaired deterministically.
    """
    counts = {"scheduled": 0, "cancelled": 0, "duplicates": 0, "unchanged": 0}
    active: dict[int, list[tuple[int, int, str]]] = {}
    for event_id, person_id, due_tick, state in db.execute(
        """SELECT
            id,
            subject_id,
            due_tick,
            state
        FROM scheduled_events
        WHERE kind='natural_death' AND subject_type='person' AND state IN ('pending','failed')
        ORDER BY due_tick,id"""
    ):
        active.setdefault(int(person_id), []).append((int(event_id), int(due_tick), state))
    living = {int(person_id): int(birth + lifespan) * DAYS_PER_YEAR for person_id, birth, lifespan in db.execute(
        "SELECT id,birth,lifespan FROM people WHERE death IS NULL ORDER BY id"
    )}
    for person_id, events in active.items():
        target = living.get(person_id)
        expected = max(current_tick, target) if target is not None else None
        kept = False
        for event_id, due_tick, state in events:
            if expected is not None and due_tick == expected and not kept:
                kept = True
                counts["unchanged"] += 1
            else:
                if cancel(db, event_id):
                    intervention(db, event_id, 'lifespan reconciliation', state)
                    counts["cancelled"] += 1
                if kept and target is not None:
                    counts["duplicates"] += 1
        if target is not None and not kept:
            due_tick = max(current_tick, target)
            replacement = schedule(
                db, due_tick=due_tick, kind="natural_death", subject_type="person", subject_id=person_id,
                payload={"person_id": person_id, "lifespan_deadline": target},
                dedupe_key=f"natural-death:{person_id}:{target}", created_tick=current_tick,
            )
            intervention(db, replacement, 'lifespan replacement', 'absent')
            counts["scheduled"] += 1
    for person_id, target in living.items():
        if person_id in active:
            continue
        due_tick = max(current_tick, target)
        replacement = schedule(
            db, due_tick=due_tick, kind="natural_death", subject_type="person", subject_id=person_id,
            payload={"person_id": person_id, "lifespan_deadline": target},
            dedupe_key=f"natural-death:{person_id}:{target}", created_tick=current_tick,
        )
        intervention(db, replacement, 'lifespan scheduling', 'absent')
        counts["scheduled"] += 1
    return counts


def drain(db, *, through_tick, handlers, batch_size=100000):
    """Drain all independent events at the boundary, limiting generated cascades."""
    checked_tick(through_tick)
    if through_tick < frontier(db):
        raise ValueError('Dispatch would rewind the world clock')
    if not db.in_transaction:
        raise RuntimeError('A boundary requires an enclosing transaction')
    initial = db.execute("""
        SELECT count(*) FROM scheduled_events WHERE state='pending' AND due_tick<=?
    """, (through_tick,)).fetchone()[0]
    remaining = initial + max(10000, initial * 2)
    processed = failed = 0
    while remaining > 0:
        limit = min(batch_size, remaining)
        done, errors = dispatch(db, through_tick=through_tick, handlers=handlers, limit=limit)
        processed += done
        failed += errors
        remaining -= done + errors
        if done + errors < limit:
            break
    if not remaining and db.execute("""
        SELECT 1 FROM scheduled_events WHERE state='pending' AND due_tick<=? LIMIT 1
    """, (through_tick,)).fetchone():
        raise ValueError('Exceeded consequence budget. Annual transaction rolled back.')
    return processed, failed


def trace(db, identity, depth=20):
    """Trace.

    Parameters: db, identity, depth.
    """
    if not 1 <= depth <= 100:
        raise ValueError('Choose a trace depth from 1 to 100')
    seen = set()
    current = identity
    for level in range(depth):
        if current in seen:
            print(f'Invalid event cycle at #{current}')
            break
        seen.add(current)
        row = db.execute("""SELECT
            e.kind,
            e.state,
            e.created_tick,
            e.due_tick,
            e.phase,
            e.subject_type,
            e.subject_id,
            e.series_id,
            c.parent,
            c.reason,
            c.requested_tick
        FROM scheduled_events e LEFT JOIN event_causes c ON c.event=e.id
            WHERE e.id=?
        """, (current,)).fetchone()
        if not row:
            print(f'No scheduled event #{current}')
            return
        kind, status, created, due, phase, subject, person, series, parent, reason, requested = row
        prefix = 'Cause' if level else 'Event'
        print(f'{prefix} #{current} {kind} | {status} | created {created}, due {due}, phase {phase}')
        if subject:
            print(f'  {subject} #{person}')
        if series is not None:
            print(f'  Series #{series}')
        for tick, action, prior, after in db.execute("""SELECT
            tick,
            action,
            prior,
            current
        FROM schedule_interventions WHERE event=? ORDER BY id DESC LIMIT 12""", (current,)):
            print(f'  Tick {tick} | {action} | {prior} to {after}')
        for attempt, tick, error in db.execute("""SELECT
            attempt,
            tick,
            error
        FROM event_failures WHERE event=? ORDER BY attempt
        """, (current,)):
            print(f'  Attempt {attempt} at {tick}: {error}')
        if parent is None:
            break
        print(f'  {reason}, requested tick {requested}')
        current = parent
    for child, kind, due, state in db.execute("""SELECT
        e.id,
        e.kind,
        e.due_tick,
        e.state
    FROM event_causes c
        JOIN scheduled_events e ON e.id=c.event WHERE c.parent=?
        ORDER BY e.due_tick,e.phase,e.id LIMIT 30
    """, (identity,)):
        print(f'  Child #{child} {kind} due {due} | {state}')


def failures(db, page=1):
    """Failures.

    Parameters: db, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        e.id,
        e.kind,
        e.due_tick,
        e.attempts,
        e.last_error
    FROM scheduled_events e WHERE state='failed'
        ORDER BY e.due_tick,e.phase,e.id LIMIT 30 OFFSET ?
    """, ((page - 1) * 30,)).fetchall()
    if not rows:
        print('No failed events on this page.')
    for event, kind, due, attempts, error in rows:
        retryable = attempts < MAX_ATTEMPTS and kind != 'work_due'
        policy = 'retry available' if retryable else 'terminal'
        print(f'#{event} {kind}, due {due} | {attempts} attempts | {policy} | {error}')
