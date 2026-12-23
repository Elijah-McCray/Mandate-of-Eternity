"""Public granary ledgers, spoilage audits, and famine-buffer grain reserves.

Implements Sections 022, 054, and 064 of the Mandate of Eternity specification:
- Settlement public granaries recording annual deposits, withdrawals, and spoilage
- Buffer ratio tracking and emergency release during lean years
- Synergy with irrigation networks for higher annual surplus deposits
- Paginated observer inspection for granaries and ledger movements
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE granary_ledgers(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    built_year INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0),
    grain_stock INTEGER NOT NULL DEFAULT 0 CHECK(grain_stock>=0),
    spoilage_rate INTEGER NOT NULL DEFAULT 4 CHECK(spoilage_rate BETWEEN 1 AND 25),
    releases_total INTEGER NOT NULL DEFAULT 0,
    audits_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('stocked','low','empty','condemned'))
);
CREATE TABLE granary_entries(
    id INTEGER PRIMARY KEY,
    granary INTEGER NOT NULL REFERENCES granary_ledgers(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('deposit','release','spoilage','audit')),
    amount INTEGER NOT NULL CHECK(amount>=0)
);
CREATE INDEX granary_entries_by_store ON granary_entries(granary,year DESC,id DESC);
"""


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _surplus_bonus(db, settlement):
    """Surplus bonus.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'irrigation_networks'):
        return 0
    row = db.execute(
        '''SELECT coalesce(max(max(0,condition-silt)),0) FROM irrigation_networks
           WHERE settlement=? AND status='active' ''',
        (settlement,),
    ).fetchone()
    return 4 if (row and row[0] >= 60) else (2 if (row and row[0] >= 30) else 0)


def step_granaries(db, year, seed):
    """Build public granaries and record annual grain deposits, spoilage, and releases."""
    sites = db.execute(
        '''SELECT
            s.id,
            s.population,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=65 AND e.treasury>=20
             AND NOT EXISTS (SELECT 1 FROM granary_ledgers g WHERE g.settlement=s.id)
           ORDER BY s.population DESC,s.id'''
    ).fetchall()
    for site, pop, _treas in sites:
        rng = rng_for(seed, 'granary-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        cap = max(40, min(300, pop))
        db.execute('UPDATE settlement_economy SET treasury=treasury-20 WHERE settlement=?', (site,))
        db.execute(
            '''INSERT OR IGNORE INTO granary_ledgers
               (settlement,built_year,capacity,grain_stock,spoilage_rate,status)
               VALUES(?,?,?,?,4,'empty')''',
            (site, year, cap, 0),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            capacity,
            grain_stock,
            spoilage_rate,
            releases_total,
            audits_total
        FROM granary_ledgers WHERE status<>'condemned' ORDER BY id'''
    ).fetchall()
    for gid, site, cap, stock, spoil_rate, releases, audits in rows:
        rng = rng_for(seed, 'granary-step', gid, year)
        deposit = 4 + rng.randrange(7) + _surplus_bonus(db, site)
        food,pop,shortage = db.execute('SELECT food,population,shortage FROM settlements WHERE id=?',(site,)).fetchone()
        deposit = min(deposit,cap-stock,max(0,food-pop//10)) if not shortage else 0
        stock += deposit
        db.execute('UPDATE settlements SET food=food-? WHERE id=?',(deposit,site))
        db.execute(
            "INSERT INTO granary_entries(granary,year,kind,amount) VALUES(?,?,'deposit',?)",
            (gid, year, deposit),
        )

        spoil = (stock * spoil_rate) // 100
        if spoil > 0:
            stock = max(0, stock - spoil)
            db.execute(
                "INSERT INTO granary_entries(granary,year,kind,amount) VALUES(?,?,'spoilage',?)",
                (gid, year, spoil),
            )

        if rng.randrange(100) < 22 and stock > 10:
            rel = min(stock, 6 + rng.randrange(12))
            stock -= rel
            db.execute('UPDATE settlements SET food=food+? WHERE id=?',(rel,site))
            releases += 1
            db.execute(
                "INSERT INTO granary_entries(granary,year,kind,amount) VALUES(?,?,'release',?)",
                (gid, year, rel),
            )

        if rng.randrange(100) < 18:
            audits += 1
            spoil_rate = max(
                2, spoil_rate - 1) if rng.randrange(100) < 60 else min(15, spoil_rate + 1)
            db.execute(
                "INSERT INTO granary_entries(granary,year,kind,amount) VALUES(?,?,'audit',0)",
                (gid, year),
            )

        ratio = (stock * 100) // cap
        status = 'empty' if stock == 0 else ('low' if ratio < 25 else 'stocked')
        db.execute(
            '''UPDATE granary_ledgers
               SET grain_stock=?,spoilage_rate=?,releases_total=?,audits_total=?,status=?
               WHERE id=?''',
            (stock, spoil_rate, releases, audits, status, gid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'granary-ledgers-enabled'):
        return
    step_granaries(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for gid, site, yr, cap, stock, spoil, rel, aud, status in page_rows(
        db,
        '''SELECT id,settlement,built_year,capacity,grain_stock,spoilage_rate,
                  releases_total,audits_total,status
           FROM granary_ledgers ORDER BY grain_stock DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Granary #{gid} site #{site} [{status}] | {stock}/{cap} grain '
            f'| spoil {spoil}% | {rel} releases, {aud} audits | built {yr}'
        )
