"""Transaction-preserving SQLite schema installation helpers."""

import re
import sqlite3


def statements(script):
    """Yield complete SQL statements, respecting strings, comments and triggers."""
    start = 0
    for i, char in enumerate(script):
        if char == ';' and sqlite3.complete_statement(script[start:i + 1]):
            yield script[start:i + 1]
            start = i + 1
    tail = script[start:]
    if tail.strip():
        if not sqlite3.complete_statement(tail + '\n;'):
            raise ValueError('Incomplete migration SQL')
        yield tail


def execute_script(db, script):
    """Execute within the caller's transaction (unlike executescript)."""
    for statement in statements(script):
        db.execute(statement)


def install_additions(db, script):
    """Install new additive objects from a source schema on older worlds."""
    for statement in statements(script):
        # Only additive DDL is permitted here. Existing data and historical
        # migrations must never be replayed by a schema reconciliation.
        sql = re.sub(r'^\s*(?:(?:--[^\n]*\n)\s*)*', '', statement)
        if not sql.strip():
            continue
        match = re.match(r'CREATE\s+(?:UNIQUE\s+)?(?:TABLE|INDEX|VIEW)\s+', sql, re.I)
        if not match:
            raise ValueError('Non-additive statement in schema reconciliation')
        if not re.match(r'IF\s+NOT\s+EXISTS\b', sql[match.end():], re.I):
            sql = sql[:match.end()] + 'IF NOT EXISTS ' + sql[match.end():]
        db.execute(sql)


def widen_checks(db, changes):
    """Rebuild affected tables and their FK descendants inside the caller's transaction.

    Keep rows, explicit indexes and triggers. Children are removed first and restored
    last, so foreign keys remain enabled and no live save is exposed halfway through.
    """
    tables = dict(db.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL"))
    altered = {name: tables[name].replace(old, new) for name, (old, new) in changes.items()
               if name in tables and old in tables[name]}
    if not altered:
        return
    affected = set(altered)
    parents = {name: {row[2] for row in db.execute(f'PRAGMA foreign_key_list("{name}")')}
               for name in tables}
    while True:
        expanded = affected | {name for name, refs in parents.items() if refs & affected}
        if expanded == affected:
            break
        affected = expanded
    order = []
    pending = set(affected)
    while pending:
        ready = sorted(name for name in pending if not ((parents[name] - {name}) & pending))
        if not ready:
            raise ValueError('Cyclic table dependency in constraint migration')
        order.extend(ready)
        pending.difference_update(ready)
    auxiliary = [sql for name, sql in db.execute("SELECT tbl_name,sql FROM sqlite_master WHERE type IN ('index','trigger') AND sql IS NOT NULL") if name in affected]
    for name in order:
        db.execute(f'CREATE TEMP TABLE "_widen_{name}" AS SELECT * FROM "{name}"')
    for name in reversed(order):
        db.execute(f'DROP TABLE "{name}"')
    for name in order:
        db.execute(altered.get(name, tables[name]))
        db.execute(f'INSERT INTO "{name}" SELECT * FROM temp."_widen_{name}"')
        db.execute(f'DROP TABLE temp."_widen_{name}"')
    for sql in auxiliary:
        db.execute(sql)
