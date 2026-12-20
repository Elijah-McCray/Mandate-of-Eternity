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
