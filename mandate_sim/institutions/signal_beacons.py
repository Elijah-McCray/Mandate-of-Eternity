"""Signal beacon towers, fuel stockpiles, and long-distance warning relays.

Implements Sections 028, 056, and 068 of the Mandate of Eternity specification:
- Ridge and pass signal towers maintaining firewood, wolf-dung, and oil reserves
- Readiness, annual test-lightings, alert relays, and neglect decay
- Paginated observer inspection for signal beacons
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE signal_beacons(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    built_year INTEGER NOT NULL,
    fuel_stock INTEGER NOT NULL DEFAULT 75 CHECK(fuel_stock BETWEEN 0 AND 100),
    condition INTEGER NOT NULL DEFAULT 88 CHECK(condition BETWEEN 0 AND 100),
    alerts_relayed INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('ready','low_fuel','dark','ruined'))
);
"""


def step_beacons(db, year, seed):
    """Build signal beacon towers and maintain fuel reserves and alert readiness."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=80 AND e.treasury>=24
             AND NOT EXISTS (SELECT 1 FROM signal_beacons b WHERE b.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'signal-beacon-new', site, year)
        if rng.randrange(100) >= 22:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO signal_beacons(settlement,built_year,fuel_stock,condition,status)
               VALUES(?,?,75,88,'ready')''',
            (site, year),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            fuel_stock,
            condition,
            alerts_relayed
        FROM signal_beacons WHERE status<>'ruined' ORDER BY id'''
    ).fetchall()
    for bid, site, fuel, cond, alerts in rows:
        rng = rng_for(seed, 'signal-beacon-step', bid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        new_cond = max(0, min(100, cond + (2 if paid else -4)))
        new_fuel = max(0, min(100, fuel + (6 if paid else -6)))
        if new_fuel >= 20 and new_cond >= 35 and rng.randrange(100) < 18:
            alerts += 1
            new_fuel = max(0, new_fuel - 10)
        if new_cond == 0:
            status = 'ruined'
        elif new_fuel == 0:
            status = 'dark'
        elif new_fuel < 30:
            status = 'low_fuel'
        else:
            status = 'ready'
        db.execute(
            '''UPDATE signal_beacons SET fuel_stock=?,condition=?,alerts_relayed=?,status=?
               WHERE id=?''',
            (new_fuel, new_cond, alerts, status, bid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'signal-beacons-enabled'):
        return
    step_beacons(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for bid, site, yr, fuel, cond, alerts, status in page_rows(
        db,
        '''SELECT id,settlement,built_year,fuel_stock,condition,alerts_relayed,status
           FROM signal_beacons ORDER BY alerts_relayed DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Beacon #{bid} site #{site} [{status}] | fuel {fuel}% cond {cond}% '
            f'| {alerts} alerts | built {yr}'
        )
