"""Annual public budget allocations across civic services and shortfall logging.

Implements Sections 026, 060, and 076 of the Mandate of Eternity specification:
- Allocates real `settlement_economy.treasury` reserves across five competing
  civic line items (`infrastructure`, `defense`, `granary`, `academy`, `medicine`).
- Records exact funded vs requested amounts (`public_budget_allocations`) so
  treasury crunches visibly starve services rather than funding them for free.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE public_budget_allocations(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    service_line TEXT NOT NULL CHECK(service_line IN ('infrastructure','defense','granary','academy','medicine')),
    amount_requested INTEGER NOT NULL CHECK(amount_requested>0),
    amount_funded INTEGER NOT NULL CHECK(amount_funded>=0 AND amount_funded<=amount_requested),
    status TEXT NOT NULL CHECK(status IN ('funded','partial','unfunded')),
    UNIQUE(settlement,year,service_line)
);
CREATE INDEX pba_by_site_yr ON public_budget_allocations(settlement,year DESC,service_line);
"""

LINES = (
    ('infrastructure', 4),
    ('defense', 3),
    ('granary', 4),
    ('academy', 2),
    ('medicine', 2),
)


@dataclass(frozen=True)
class BudgetSummary:
    """Compact summary of annual public budget funding across service lines."""
    funded: int
    partial: int
    unfunded: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_budgets(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    has_se = _has_table(db, 'settlement_economy')
    funded = 0
    partial = 0
    unfunded = 0
    for (site_id,) in sites:
        available = 20
        if has_se:
            row = db.execute(
                'SELECT treasury FROM settlement_economy WHERE settlement=?', (site_id,)
            ).fetchone()
            available = max(0, row[0] - 4) if row else 0
        rng = rng_for(seed, 'pub-budget', site_id, year)
        spent = 0
        for line, base_req in LINES:
            req = base_req + rng.randrange(3)
            alloc = min(req, max(0, available - spent))
            spent += alloc
            if alloc >= req:
                st = 'funded'
                funded += 1
            elif alloc > 0:
                st = 'partial'
                partial += 1
            else:
                st = 'unfunded'
                unfunded += 1
            db.execute(
                '''INSERT OR IGNORE INTO public_budget_allocations
                   (settlement,year,service_line,amount_requested,amount_funded,status)
                   VALUES(?,?,?,?,?,?)''',
                (site_id, year, line, req, alloc, st),
            )
        if has_se and spent > 0:
            db.execute(
                'UPDATE settlement_economy SET treasury=max(0,treasury-?) WHERE settlement=?',
                (spent, site_id),
            )
    return BudgetSummary(funded, partial, unfunded)


def step(world, year):
    if not rules.get(world.db, 'public-budgets-enabled'):
        return
    _step_budgets(world.db, year, world.seed)


def inspect(db, page=1):
    """Display annual settlement public budget allocations and shortfalls."""
    for bid, site_id, yr, line, req, fnd, status in page_rows(
        db,
        '''SELECT id,settlement,year,service_line,amount_requested,amount_funded,status
           FROM public_budget_allocations ORDER BY year DESC,settlement,service_line''',
        (),
        page,
    ):
        print(
            f'Budget #{bid} | site #{site_id} yr {yr} | {line:14s} | '
            f'{fnd}/{req} | {status}'
        )
