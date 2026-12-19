"""Long-distance merchant caravans, escorts, tolls and regional exchange.

Implements Sections 027, 058 and 077 of the Mandate of Eternity specification:
- Organized merchant caravans moving coin/goods between allied settlements
- Escort readiness, road-hazard delays, toll payments and profit settlement
- Trust reinforcement between towns joined by recurring caravan routes
- Paginated observer inspection for active and completed caravans
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE merchant_caravans(
    id INTEGER PRIMARY KEY,
    origin INTEGER NOT NULL REFERENCES settlements(id),
    destination INTEGER NOT NULL REFERENCES settlements(id),
    merchant INTEGER NOT NULL REFERENCES people(id),
    cargo TEXT NOT NULL CHECK(cargo IN ('grain','ore','tools','cloth','herbs')),
    units INTEGER NOT NULL CHECK(units>0),
    capital INTEGER NOT NULL CHECK(capital>0),
    departed_year INTEGER NOT NULL,
    arrived_year INTEGER,
    toll_paid INTEGER NOT NULL DEFAULT 0,
    profit INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('in_transit','delivered','delayed','turned_back')),
    CHECK(origin<>destination)
);
CREATE INDEX caravans_by_origin ON merchant_caravans(origin,departed_year DESC,id DESC);
CREATE INDEX caravans_by_dest ON merchant_caravans(destination,status,id DESC);
"""

CARGOS = ('grain', 'ore', 'tools', 'cloth', 'herbs')


def dispatch_and_settle(db, year, seed):
    """Dispatch new merchant caravans along friendly routes and settle arriving ones."""
    in_transit = db.execute(
        '''SELECT
            id,
            origin,
            destination,
            merchant,
            cargo,
            units,
            capital
        FROM merchant_caravans WHERE status IN ('in_transit','delayed') ORDER BY id'''
    ).fetchall()
    for cid, orig, dest, merch, cargo, units, cap in in_transit:
        rng = rng_for(seed, 'caravan-arrive', cid, year)
        roll = rng.randrange(100)
        if roll < 15:
            db.execute("UPDATE merchant_caravans SET status='delayed' WHERE id=?", (cid,))
            continue
        toll = max(1, cap // 10)
        profit = max(0, (units * 2 + rng.randrange(-2, 7)) - toll)
        if roll >= 90:
            db.execute(
                "UPDATE merchant_caravans SET status='turned_back',arrived_year=?,toll_paid=? WHERE id=?",
                (year, 0, cid),
            )
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (cap, orig),
            )
            continue
        db.execute(
            "UPDATE merchant_caravans SET status='delivered',arrived_year=?,toll_paid=?,profit=? WHERE id=?",
            (year, toll, profit, cid),
        )
        db.execute(
            'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
            (cap + profit, orig),
        )
        db.execute(
            'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
            (toll, dest),
        )
        first_s, second_s = (orig, dest) if orig < dest else (dest, orig)
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='regional_relations'").fetchone():
            db.execute(
                '''UPDATE regional_relations SET trust=min(100,trust+1)
                   WHERE first=? AND second=?''',
                (first_s, second_s),
            )

    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=80 AND e.treasury>=40 ORDER BY e.treasury DESC,s.id LIMIT 6'''
    ).fetchall()
    if len(sites) < 2:
        return
    for i, (orig, _treas) in enumerate(sites):
        rng = rng_for(seed, 'caravan-out', orig, year)
        if rng.randrange(100) >= 35:
            continue
        dest = sites[(i + 1 + rng.randrange(len(sites) - 1)) % len(sites)][0]
        if dest == orig:
            continue
        merch = db.execute(
            '''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
               WHERE p.home=? AND p.death IS NULL AND f.profession='merchant'
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (orig,),
        ).fetchone()
        if not merch:
            continue
        cap = 12 + rng.randrange(12)
        if not db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (cap, orig, cap + 20),
        ).rowcount:
            continue
        cargo = CARGOS[rng.randrange(len(CARGOS))]
        units = 4 + rng.randrange(8)
        cid = db.execute(
            '''INSERT INTO merchant_caravans
            (origin,destination,merchant,cargo,units,capital,departed_year,status)
            VALUES(?,?,?,?,?,?,?,'in_transit')''',
            (orig, dest, merch[0], cargo, units, cap, year),
        ).lastrowid
        record(db, year, 'caravan_dispatched', merch[0],
               f'Caravan #{cid} ({units} {cargo}) departed #{orig} for #{dest}')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'caravans-enabled'):
        return
    dispatch_and_settle(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,origin,destination,merchant,cargo,units,capital,profit,status,departed_year
                 FROM merchant_caravans WHERE origin=? OR destination=?
                 ORDER BY departed_year DESC,id DESC'''
        args = (site, site)
    else:
        sql = '''SELECT id,origin,destination,merchant,cargo,units,capital,profit,status,departed_year
                 FROM merchant_caravans ORDER BY departed_year DESC,id DESC'''
        args = ()
    for cid, orig, dest, merch, cargo, units, cap, prof, status, yr in page_rows(db, sql, args, page):
        print(
            f'#{cid} #{orig}->#{dest} [{status}] | {units} {cargo} (merch #{merch}) '
            f'| cap {cap} profit {prof:+d} | yr {yr}'
        )
