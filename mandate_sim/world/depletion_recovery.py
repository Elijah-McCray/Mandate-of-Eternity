"""Ecological depletion, pollution accumulation and long-cycle natural recovery.

Implements Section 090 of the Mandate of Eternity specification:
- Per-settlement resource reserve indices (timber, ore veins, qi beds, herb flora)
- Extraction wear from population/economy pressure and pollution drag
- Slow natural regeneration cycles when pressure is low
- Status grading (abundant, strained, depleted, recovering)
- Paginated observer inspection for ecological ledgers
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ecological_ledgers(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    resource TEXT NOT NULL CHECK(resource IN ('timber','ore_vein','qi_bed','herb_flora')),
    reserve INTEGER NOT NULL CHECK(reserve BETWEEN 0 AND 100),
    pollution INTEGER NOT NULL DEFAULT 0 CHECK(pollution BETWEEN 0 AND 100),
    last_year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('abundant','steady','strained','depleted')),
    PRIMARY KEY(settlement,resource)
);
CREATE TABLE ecological_history(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    resource TEXT NOT NULL,
    year INTEGER NOT NULL,
    reserve_after INTEGER NOT NULL,
    pollution_after INTEGER NOT NULL,
    net_delta INTEGER NOT NULL,
    PRIMARY KEY(settlement,resource,year)
);
"""

RESOURCES = ('timber', 'ore_vein', 'qi_bed', 'herb_flora')


def _has_table(db, name):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def ensure_rows(db, year):
    """Ensure rows.

    Parameters: db, year.
    """
    sites = db.execute('SELECT id,qi FROM settlements ORDER BY id').fetchall()
    for site, qi in sites:
        for res in RESOURCES:
            init = min(100, max(35, 55 + (qi // 4 if res == 'qi_bed' else 10)))
            db.execute(
                '''INSERT OR IGNORE INTO ecological_ledgers
                   (settlement,resource,reserve,pollution,last_year,status)
                   VALUES(?,?,?,0,?,'steady')''',
                (site, res, init, year),
            )


def update_ecology(db, year):
    """Apply annual extraction pressure, pollution drift, and slow natural recovery."""
    ensure_rows(db, year)
    has_site_pollution = _has_table(db, 'ecological_pollution_sites')
    rows = db.execute(
        '''SELECT
            l.settlement,
            l.resource,
            l.reserve,
            l.pollution,
            s.population,
            s.shortage
        FROM ecological_ledgers l JOIN settlements s ON s.id=l.settlement
           ORDER BY l.settlement,l.resource'''
    ).fetchall()
    for site, res, reserve, poll, pop, shortage in rows:
        # The resource ledger retains its own history, but never masks the
        # actual fictional residue field delivered by industry or trade.
        field_pollution = 0
        if has_site_pollution:
            prow = db.execute(
                'SELECT pollution_load FROM ecological_pollution_sites WHERE settlement=?', (site,)
            ).fetchone()
            field_pollution = prow[0] if prow else 0
        effective_pollution = max(poll, field_pollution)
        pressure = max(1, pop // 120 + (1 if shortage and res in ('timber', 'herb_flora') else 0))
        recovery = 3 if (effective_pollution < 25 and pressure <= 2) else (1 if effective_pollution < 50 else 0)
        delta = recovery - pressure
        new_res = max(0, min(100, reserve + delta))
        new_poll = max(0, min(100, effective_pollution + (1 if pressure >= 3 else -1)))
        if new_res >= 75:
            status = 'abundant'
        elif new_res >= 45:
            status = 'steady'
        elif new_res >= 20:
            status = 'strained'
        else:
            status = 'depleted'
        db.execute(
            '''UPDATE ecological_ledgers SET reserve=?,pollution=?,last_year=?,status=?
               WHERE settlement=? AND resource=?''',
            (new_res, new_poll, year, status, site, res),
        )
        db.execute(
            '''INSERT OR REPLACE INTO ecological_history
               (settlement,resource,year,reserve_after,pollution_after,net_delta)
               VALUES(?,?,?,?,?,?)''',
            (site, res, year, new_res, new_poll, delta),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'depletion-tracking-enabled'):
        return
    update_ecology(world.db, year)


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT settlement,resource,reserve,pollution,status,last_year
                 FROM ecological_ledgers WHERE settlement=? ORDER BY resource'''
        args = (site,)
    else:
        sql = '''SELECT settlement,resource,reserve,pollution,status,last_year
                 FROM ecological_ledgers ORDER BY settlement,resource'''
        args = ()
    for s_id, res, reserve, poll, status, yr in page_rows(db, sql, args, page):
        print(
            f'site #{s_id} {res:10s} [{status:8s}] | reserve {reserve}% '
            f'| pollution {poll}% | yr {yr}'
        )
