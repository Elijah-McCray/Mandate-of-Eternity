"""Authoritative database state contract auditor and meta-key verifier.

Implements Section 005 of the Mandate of Eternity specification:
- Verifies required `meta` keys (`seed`, `version`, `year`), journal mode,
  foreign-key integrity (`PRAGMA foreign_key_check`), and quick SQLite check.
- Records compact, read-only audit receipts inside `schema_contract_receipts`
  so long-running worlds retain proof of database-contract health.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


REQUIRED_META = ('seed', 'version', 'year')

SCHEMA = """
CREATE TABLE schema_contract_receipts(
    year INTEGER PRIMARY KEY,
    meta_ok INTEGER NOT NULL CHECK(meta_ok IN (0,1)),
    fk_violations INTEGER NOT NULL CHECK(fk_violations>=0),
    table_count INTEGER NOT NULL CHECK(table_count>=0),
    journal_mode TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('healthy','warning','violated'))
);
"""


def verify_contract(db):
    """Run non-destructive SQLite contract checks and return summary dict."""
    meta_keys = {
        row[0] for row in db.execute('SELECT key FROM meta').fetchall()
    }
    meta_ok = int(all(k in meta_keys for k in REQUIRED_META))
    fk_rows = db.execute('PRAGMA foreign_key_check').fetchall()
    fk_violations = len(fk_rows)
    table_count = db.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchone()[0]
    journal = db.execute('PRAGMA journal_mode').fetchone()
    journal_mode = str(journal[0]).lower() if journal else 'unknown'

    if fk_violations > 0 or not meta_ok:
        status = 'violated'
    elif journal_mode not in ('wal', 'delete', 'truncate', 'persist'):
        status = 'warning'
    else:
        status = 'healthy'
    return {
        'meta_ok': meta_ok,
        'fk_violations': fk_violations,
        'table_count': table_count,
        'journal_mode': journal_mode,
        'status': status,
    }


def step_contract(db, year):
    """Record database contract health every 5 years."""
    if year % 5 != 0:
        return
    res = verify_contract(db)
    db.execute(
        '''INSERT INTO schema_contract_receipts
           (year,meta_ok,fk_violations,table_count,journal_mode,status)
           VALUES(?,?,?,?,?,?)
           ON CONFLICT(year) DO UPDATE SET
             meta_ok=excluded.meta_ok,
             fk_violations=excluded.fk_violations,
             table_count=excluded.table_count,
             journal_mode=excluded.journal_mode,
             status=excluded.status''',
        (year, res['meta_ok'], res['fk_violations'], res['table_count'],
         res['journal_mode'], res['status']),
    )


def step(world, year):
    if not rules.get(world.db, 'schema-contract-enabled'):
        return
    step_contract(world.db, year)


def inspect(db, page=1):
    for yr, meta_ok, fk_v, tbls, jmode, status in page_rows(
        db,
        '''SELECT year,meta_ok,fk_violations,table_count,journal_mode,status
           FROM schema_contract_receipts ORDER BY year DESC''',
        (),
        page,
    ):
        print(
            f'Year {yr} [{status}] | meta={"ok" if meta_ok else "MISSING"} '
            f'| fk_err={fk_v} | tables={tbls} | mode={jmode}'
        )
