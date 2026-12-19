"""Seasonal drought records, dry-spell tracking, and reserve drawdown logs.

Implements Sections 017, 058, and 097 of the Mandate of Eternity specification:
- Multi-year drought logs capturing severity, duration, and mitigation response
- Synergy with stocked public granaries softening economic drawdown
- Paginated observer inspection for drought logs
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE drought_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 5),
    days_dry INTEGER NOT NULL CHECK(days_dry>0),
    mitigated INTEGER NOT NULL DEFAULT 0 CHECK(mitigated IN (0,1)),
    outcome TEXT NOT NULL CHECK(outcome IN ('buffered','strained','parched'))
);
CREATE INDEX drought_logs_by_site ON drought_logs(settlement,year DESC,id DESC);
"""


def _has_table(db, name):
    """
     * Has table.
     *
     * Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _has_granary_buffer(db, settlement):
    """
     * Has granary buffer.
     *
     * Parameters: db, settlement.
    """
    if not _has_table(db, 'granary_ledgers'):
        return False
    return bool(
        db.execute(
            "SELECT 1 FROM granary_ledgers WHERE settlement=? AND status='stocked' LIMIT 1",
            (settlement,),
        ).fetchone()
    )


def step_droughts(db, year, seed):
    """Evaluate seasonal drought events and record mitigation outcomes."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 24').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'drought-log', site, year)
        if rng.randrange(100) >= 10:
            continue
        severity = 1 + rng.randrange(5)
        days_dry = 25 + severity * 18 + rng.randrange(15)
        buffered = _has_granary_buffer(db, site)
        if buffered and severity <= 3:
            outcome = 'buffered'
            mitigated = 1
        elif severity <= 3:
            outcome = 'strained'
            mitigated = 0
            db.execute(
                'UPDATE settlement_economy SET treasury=max(0,treasury-2) WHERE settlement=?',
                (site,),
            )
        else:
            outcome = 'parched'
            mitigated = int(buffered)
            loss = 2 if buffered else 4
            db.execute(
                'UPDATE settlement_economy SET treasury=max(0,treasury-?) WHERE settlement=?',
                (loss, site),
            )
        db.execute(
            '''INSERT INTO drought_logs(settlement,year,severity,days_dry,mitigated,outcome)
               VALUES(?,?,?,?,?,?)''',
            (site, year, severity, days_dry, mitigated, outcome),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'drought-logs-enabled'):
        return
    step_droughts(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for did, site, yr, sev, days, mit, outcome in page_rows(
        db,
        '''SELECT id,settlement,year,severity,days_dry,mitigated,outcome
           FROM drought_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        flag = 'mitigated' if mit else 'unmitigated'
        print(
            f'Drought #{did} site #{site} yr {yr} [{outcome}] | sev {sev}/5 '
            f'| {days} dry days | {flag}'
        )
