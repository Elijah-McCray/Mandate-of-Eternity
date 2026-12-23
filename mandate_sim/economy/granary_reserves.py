"""Municipal granary stock reserves, spoilage decay, and climate-triggered famine relief.

Implements Sections 020, 027, and 076 of the Mandate of Eternity specification:
- Stores finite grain stocks (`granary_reserves`) capped by storage capacity.
- Logs annual inflows from `harvest_records`, natural spoilage losses, and
  emergency disbursements (`granary_movements`) during dry/frost years.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE granary_reserves(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    capacity INTEGER NOT NULL CHECK(capacity>0),
    stock_units INTEGER NOT NULL DEFAULT 0 CHECK(stock_units>=0 AND stock_units<=capacity),
    status TEXT NOT NULL CHECK(status IN ('full','adequate','low','empty')),
    updated_year INTEGER NOT NULL
);
CREATE TABLE granary_movements(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('deposit','spoilage','relief_disbursed','transfer_out','transfer_in')),
    units INTEGER NOT NULL CHECK(units>=0),
    stock_after INTEGER NOT NULL CHECK(stock_after>=0)
);
CREATE INDEX gm_by_site_yr ON granary_movements(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class GranaryPulse:
    """Compact summary of an annual granary stock adjustment."""
    deposited: int
    spoilage: int
    relief: int


def _status_for(stock, cap):
    if stock <= 0:
        return 'empty'
    if stock <= cap // 4:
        return 'low'
    if stock >= (cap * 85) // 100:
        return 'full'
    return 'adequate'


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_granaries(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_clim = _has_table(db, 'climate_year_states')
    has_harv = _has_table(db, 'harvest_records')
    for (site_id,) in sites:
        row = db.execute(
            'SELECT capacity,stock_units,updated_year FROM granary_reserves WHERE settlement=?',
            (site_id,),
        ).fetchone()
        if not row:
            db.execute(
                '''INSERT INTO granary_reserves(settlement,capacity,stock_units,status,updated_year)
                   VALUES(?,200,0,'empty',?)''',
                (site_id, year),
            )
            cap, stock = 200, 0
        else:
            cap, stock, updated = row
            if updated >= year:
                continue
        # 1. Deposit modest share of actual grain harvest.
        deposit = 0
        if has_harv:
            hrow = db.execute(
                '''SELECT actual_yield FROM harvest_records
                   WHERE settlement=? AND year=? AND crop_kind='grain' ''',
                (site_id, year),
            ).fetchone()
            if hrow:
                deposit = max(0, hrow[0] // 5)
        food, population, shortage = db.execute('SELECT food,population,shortage FROM settlements WHERE id=?', (site_id,)).fetchone()
        deposit = min(deposit, max(0,food-population//10)) if not shortage else 0
        after_dep = min(cap, stock + deposit)
        actual_dep = after_dep - stock
        stock = after_dep
        if actual_dep > 0:
            db.execute('UPDATE settlements SET food=food-? WHERE id=?', (actual_dep,site_id))
            db.execute(
                '''INSERT INTO granary_movements(settlement,year,kind,units,stock_after)
                   VALUES(?,?,'deposit',?,?)''',
                (site_id, year, actual_dep, stock),
            )
        # 2. Natural storage spoilage.
        spoil = min(stock, max(1, stock // 25)) if stock > 0 else 0
        if spoil > 0:
            stock -= spoil
            db.execute(
                '''INSERT INTO granary_movements(settlement,year,kind,units,stock_after)
                   VALUES(?,?,'spoilage',?,?)''',
                (site_id, year, spoil, stock),
            )
        # 3. Emergency relief during dry/frost shocks.
        disbursed = 0
        if has_clim:
            crow = db.execute(
                '''SELECT regime FROM climate_year_states
                   WHERE settlement=? AND year=? AND regime IN ('dry','frost')''',
                (site_id, year),
            ).fetchone()
            if crow and stock > 0:
                disbursed = min(stock, 24)
                stock -= disbursed
                db.execute('UPDATE settlements SET food=food+? WHERE id=?', (disbursed,site_id))
                db.execute(
                    '''INSERT INTO granary_movements(settlement,year,kind,units,stock_after)
                       VALUES(?,?,'relief_disbursed',?,?)''',
                    (site_id, year, disbursed, stock),
                )
        db.execute(
            '''UPDATE granary_reserves
               SET stock_units=?,status=?,updated_year=? WHERE settlement=?''',
            (stock, _status_for(stock, cap), year, site_id),
        )


def step(world, year):
    if not rules.get(world.db, 'granary-reserves-enabled'):
        return
    _step_granaries(world.db, year, world.seed)


def inspect(db, page=1):
    """Display municipal granary reserves, capacity, and fill status."""
    for site_id, stock, cap, status, yr in page_rows(
        db,
        '''SELECT settlement,stock_units,capacity,status,updated_year
           FROM granary_reserves ORDER BY stock_units ASC,settlement''',
        (),
        page,
    ):
        print(
            f'Granary site #{site_id} | {stock}/{cap} units | {status} (yr {yr})'
        )
