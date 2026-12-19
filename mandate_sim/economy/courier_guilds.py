"""Regional courier relay stations, dispatch reliability and fee accounting.

Implements Sections 027, 052 and 106 of the Mandate of Eternity specification:
- Relay stations stationed at connected settlements
- Dispatch counts, delivery reliability tracking, and fee revenue
- Condition maintenance reflecting local treasury funding
- Paginated observer inspection for relay stations
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE courier_relays(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    condition INTEGER NOT NULL DEFAULT 85 CHECK(condition BETWEEN 0 AND 100),
    dispatches_total INTEGER NOT NULL DEFAULT 0,
    delivered_total INTEGER NOT NULL DEFAULT 0,
    revenue_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','worn','closed'))
);
"""


def step_relays(db, year, seed):
    """Open courier relays in connected towns and settle annual dispatches and maintenance."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=75 AND e.treasury>=20
             AND NOT EXISTS (SELECT 1 FROM courier_relays r WHERE r.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'relay-open', site, year)
        if rng.randrange(100) >= 25:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO courier_relays(settlement,opened_year,condition,status)
               VALUES(?,?,85,'active')''',
            (site, year),
        )

    relays = db.execute(
        '''SELECT
            id,
            settlement,
            condition,
            dispatches_total,
            delivered_total,
            revenue_total
        FROM courier_relays WHERE status IN ('active','worn') ORDER BY id'''
    ).fetchall()
    for rid, site, cond, disp, deliv, rev in relays:
        rng = rng_for(seed, 'relay-step', rid, year)
        sent = 2 + rng.randrange(5)
        success_rate = max(40, min(98, 50 + cond // 2))
        arrived = sum(1 for _ in range(sent) if rng.randrange(100) < success_rate)
        fee = arrived
        if fee:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (fee, site),
            )
        paid = bool(db.execute(
            'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=12',
            (site,),
        ).rowcount)
        new_cond = min(100, cond + 2) if paid else max(0, cond - 4)
        new_status = 'closed' if new_cond == 0 else ('worn' if new_cond < 35 else 'active')
        db.execute(
            '''UPDATE courier_relays SET condition=?,dispatches_total=?,delivered_total=?,
               revenue_total=?,status=? WHERE id=?''',
            (new_cond, disp + sent, deliv + arrived, rev + fee, new_status, rid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'courier-relays-enabled'):
        return
    step_relays(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for rid, site, yr, cond, disp, deliv, rev, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,condition,dispatches_total,delivered_total,revenue_total,status
           FROM courier_relays ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'Relay #{rid} site #{site} [{status}] | cond {cond}% '
            f'| {deliv}/{disp} delivered | rev {rev} | opened {yr}'
        )
