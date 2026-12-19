"""Canonical counter definitions and semantic ratio evaluator for observer queries.

Implements Section 82 of the Mandate of Eternity specification:
- Separates exact ratio definitions (numerator, denominator, unit, scope,
  source tables) so observers distinguish e.g. breakthrough success rate vs
  sample size, and never treat raw event counts as quality.
- Read-only against existing SQLite tables; gracefully reports missing tables.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows


@dataclass(frozen=True)
class CounterDef:
    key: str
    unit: str
    description: str
    num_table: str
    num_sql: str
    den_table: str
    den_sql: str


DEFINITIONS = (
    CounterDef(
        'breakthrough-ready-share',
        '%',
        'Share of assessed cultivators rated ready for breakthrough',
        'breakthrough_assessments',
        "SELECT count(*) FROM breakthrough_assessments WHERE verdict='ready'",
        'breakthrough_assessments',
        'SELECT count(*) FROM breakthrough_assessments',
    ),
    CounterDef(
        'household-distress-share',
        '%',
        'Share of tracked households in distressed solvency',
        'household_budgets',
        "SELECT count(*) FROM household_budgets WHERE solvency='distressed'",
        'household_budgets',
        'SELECT count(*) FROM household_budgets',
    ),
    CounterDef(
        'craft-master-fine-share',
        '%',
        'Share of completed craft orders graded master or fine',
        'craft_orders',
        "SELECT count(*) FROM craft_orders WHERE status='completed' AND grade IN ('master','fine')",
        'craft_orders',
        "SELECT count(*) FROM craft_orders WHERE status='completed'",
    ),
    CounterDef(
        'logistics-ontime-share',
        '%',
        'Share of resolved freight dispatches delivered without delay penalty',
        'logistics_dispatches',
        "SELECT count(*) FROM logistics_dispatches WHERE status='delivered' AND delay_penalty=0",
        'logistics_dispatches',
        "SELECT count(*) FROM logistics_dispatches WHERE status IN ('delivered','lost')",
    ),
    CounterDef(
        'charter-certified-share',
        '%',
        'Share of audited settlements certified under trade charters',
        'charter_compliance_audits',
        "SELECT count(*) FROM charter_compliance_audits WHERE tier='certified'",
        'charter_compliance_audits',
        'SELECT count(*) FROM charter_compliance_audits',
    ),
    CounterDef(
        'failure-systemic-share',
        '%',
        'Share of recorded failure cascades reaching systemic status (3+ hops)',
        'failure_cascades',
        "SELECT count(*) FROM failure_cascades WHERE status='systemic'",
        'failure_cascades',
        'SELECT count(*) FROM failure_cascades',
    ),
    CounterDef(
        'realm-verification-share',
        '%',
        'Share of proposed alternate cultivation paths reaching verified status',
        'discovered_realm_paths',
        "SELECT count(*) FROM discovered_realm_paths WHERE status='verified'",
        'discovered_realm_paths',
        'SELECT count(*) FROM discovered_realm_paths',
    ),
)


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def evaluate_all(db):
    """Return list of dicts with exact numerator, denominator, and ratio."""
    out = []
    for d in DEFINITIONS:
        if not (_has_table(db, d.num_table) and _has_table(db, d.den_table)):
            out.append({
                'key': d.key,
                'status': 'table_pending',
                'num': 0,
                'den': 0,
                'value': None,
                'unit': d.unit,
                'description': d.description,
            })
            continue
        num = db.execute(d.num_sql).fetchone()[0]
        den = db.execute(d.den_sql).fetchone()[0]
        val = round((num * 100.0) / den, 1) if den > 0 else None
        out.append({
            'key': d.key,
            'status': 'ok',
            'num': num,
            'den': den,
            'value': val,
            'unit': d.unit,
            'description': d.description,
        })
    return out


def inspect(db, page=1):
    rows = evaluate_all(db)
    print(f'Canonical counter definitions ({len(rows)} metrics):')
    for r in rows:
        if r['status'] == 'table_pending':
            print(f"  {r['key']:28s} | pending | {r['description']}")
        elif r['value'] is None:
            print(f"  {r['key']:28s} | n/a (0/0) | {r['description']}")
        else:
            print(
                f"  {r['key']:28s} | {r['value']:5.1f}{r['unit']} "
                f"({r['num']}/{r['den']}) | {r['description']}"
            )
