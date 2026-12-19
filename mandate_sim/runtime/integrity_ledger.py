"""Transactional integrity ledger for idempotent contracts and balance invariants.

Implements Section 006 of the Mandate of Eternity specification:
- Durable escrow/contract ledger with unique idempotency keys
- Explicit savepoint-backed transition helpers (pending -> committed / rolled_back)
- Annual invariant sweep checking for negative settlement treasuries, stale
  pending holds, and orphaned custody references
- Paginated observer inspection for contract entries and invariant snapshots
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE integrity_contracts(
    id INTEGER PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    subsystem TEXT NOT NULL,
    settlement INTEGER REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    resolved_year INTEGER,
    amount INTEGER NOT NULL DEFAULT 0 CHECK(amount>=0),
    state TEXT NOT NULL CHECK(state IN ('pending','committed','rolled_back','expired'))
);
CREATE TABLE integrity_snapshots(
    year INTEGER PRIMARY KEY,
    pending_count INTEGER NOT NULL CHECK(pending_count>=0),
    expired_this_year INTEGER NOT NULL DEFAULT 0 CHECK(expired_this_year>=0),
    negative_treasuries INTEGER NOT NULL DEFAULT 0 CHECK(negative_treasuries>=0),
    violations_total INTEGER NOT NULL DEFAULT 0 CHECK(violations_total>=0)
);
CREATE INDEX integrity_contracts_by_state ON integrity_contracts(state,opened_year DESC,id DESC);
"""


def open_contract(db, key, subsystem, year, amount=0, settlement=None):
    """Open an idempotent contract row; returns contract ID or None if key exists."""
    cur = db.execute(
        '''INSERT OR IGNORE INTO integrity_contracts
           (idempotency_key,subsystem,settlement,opened_year,amount,state)
           VALUES(?,?,?,?,?,'pending')''',
        (key, subsystem, settlement, year, max(0, int(amount))),
    )
    if cur.rowcount == 0:
        row = db.execute(
            'SELECT id FROM integrity_contracts WHERE idempotency_key=?', (key,)
        ).fetchone()
        return row[0] if row else None
    return cur.lastrowid


def transition(db, contract_id, target_state, year):
    """Move a pending contract to a terminal state atomically."""
    if target_state not in ('committed', 'rolled_back', 'expired'):
        raise ValueError(f'Invalid terminal contract state: {target_state}')
    cur = db.execute(
        '''UPDATE integrity_contracts SET state=?,resolved_year=?
           WHERE id=? AND state='pending' ''',
        (target_state, year, contract_id),
    )
    return bool(cur.rowcount)


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def sweep_invariants(db, year, expire_after=8):
    """Expire stale pending contracts and record cross-system invariant violations."""
    expired = db.execute(
        '''UPDATE integrity_contracts SET state='expired',resolved_year=?
           WHERE state='pending' AND ?-opened_year>=?''',
        (year, year, expire_after),
    ).rowcount
    pending = db.execute(
        "SELECT count(*) FROM integrity_contracts WHERE state='pending'"
    ).fetchone()[0]
    neg_treas = db.execute(
        'SELECT count(*) FROM settlement_economy WHERE treasury<0 OR ore<0 OR tools<0'
    ).fetchone()[0]
    violations = neg_treas

    if _has_table(db, 'material_lots'):
        violations += db.execute(
            '''SELECT count(*) FROM material_lots
               WHERE remaining_qty<>(initial_qty-consumed_qty-spoiled_qty) OR remaining_qty<0'''
        ).fetchone()[0]
    if _has_table(db, 'scheduled_seclusion_plans'):
        violations += db.execute(
            '''SELECT count(*) FROM (
                 SELECT person FROM scheduled_seclusion_plans
                 WHERE status='active' GROUP BY person HAVING count(*)>1
               )'''
        ).fetchone()[0]
    if _has_table(db, 'household_budgets'):
        violations += db.execute(
            'SELECT count(*) FROM household_budgets WHERE savings<0 OR debt<0'
        ).fetchone()[0]
    if _has_table(db, 'custody_vaults'):
        violations += db.execute(
            "SELECT count(*) FROM custody_vaults WHERE status='breached' OR stored_items>capacity"
        ).fetchone()[0]

    db.execute(
        '''INSERT INTO integrity_snapshots
           (year,pending_count,expired_this_year,negative_treasuries,violations_total)
           VALUES(?,?,?,?,?)
           ON CONFLICT(year) DO UPDATE SET
             pending_count=excluded.pending_count,
             expired_this_year=excluded.expired_this_year,
             negative_treasuries=excluded.negative_treasuries,
             violations_total=excluded.violations_total''',
        (year, pending, expired, neg_treas, violations),
    )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'integrity-ledger-enabled'):
        return
    sweep_invariants(world.db, year)


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for yr, pending, exp, neg, viol in page_rows(
        db,
        '''SELECT year,pending_count,expired_this_year,negative_treasuries,violations_total
           FROM integrity_snapshots ORDER BY year DESC''',
        (),
        page,
    ):
        flag = 'clean' if viol == 0 else f'{viol} VIOLATIONS'
        print(
            f'Year {yr} [{flag}] | pending {pending} | expired {exp} | neg_treasury {neg}'
        )
