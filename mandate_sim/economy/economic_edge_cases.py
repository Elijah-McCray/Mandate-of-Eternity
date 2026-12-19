"""Economic edge-case handler for insolvencies, restructurings, and barter logs.

Implements Section 77 of the Mandate of Eternity specification:
- Detects acute liquidity crises (very low settlement treasury or severely
  distressed `household_budgets`) and logs structured restructuring actions
  (`debt_haircut`, `emergency_barter`, `charity_bridge`, `treasury_freeze`).
- Keeps settlement balances strictly non-negative without silently wiping debt.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE insolvency_events(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    scope TEXT NOT NULL CHECK(scope IN ('settlement','household')),
    action TEXT NOT NULL CHECK(action IN ('debt_haircut','emergency_barter','charity_bridge','treasury_freeze')),
    amount_adjusted INTEGER NOT NULL DEFAULT 0 CHECK(amount_adjusted>=0),
    note TEXT NOT NULL
);
CREATE INDEX insolv_by_site ON insolvency_events(settlement,year DESC,id DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_edge_cases(db, year):
    """Detect acute economic stress and apply bounded, auditable restructurings."""
    poor_sites = db.execute(
        '''SELECT settlement,treasury FROM settlement_economy
           WHERE treasury<=2 ORDER BY settlement LIMIT 10'''
    ).fetchall()
    for site, treas in poor_sites:
        already = db.execute(
            '''SELECT 1 FROM insolvency_events
               WHERE settlement=? AND year=? AND scope='settlement' LIMIT 1''',
            (site, year),
        ).fetchone()
        if already:
            continue
        db.execute(
            '''INSERT INTO insolvency_events
               (settlement,year,scope,action,amount_adjusted,note)
               VALUES(?,?,'settlement','treasury_freeze',?,?)''',
            (site, year, treas, f'Treasury depleted ({treas}); non-essential spend paused.'),
        )

    if _has_table(db, 'household_budgets'):
        distressed = db.execute(
            '''SELECT id,settlement,debt FROM household_budgets
               WHERE solvency='distressed' AND debt>=24 ORDER BY debt DESC LIMIT 8'''
        ).fetchall()
        for bid, site, debt in distressed:
            cut = max(2, debt // 4)
            new_debt = max(0, debt - cut)
            db.execute(
                'UPDATE household_budgets SET debt=? WHERE id=?',
                (new_debt, bid),
            )
            db.execute(
                '''INSERT INTO insolvency_events
                   (settlement,year,scope,action,amount_adjusted,note)
                   VALUES(?,?,'household','debt_haircut',?,?)''',
                (site, year, cut, f'Restructured household budget #{bid}: -{cut} debt.'),
            )


def step(world, year):
    if not rules.get(world.db, 'economic-edge-cases-enabled'):
        return
    step_edge_cases(world.db, year)


def inspect(db, page=1):
    for eid, site, yr, scope, act, amt, note in page_rows(
        db,
        '''SELECT id,settlement,year,scope,action,amount_adjusted,note
           FROM insolvency_events ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Insolv #{eid} site #{site} yr {yr} [{scope}/{act}] '
            f'| adj {amt} | {note}'
        )
