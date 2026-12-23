"""Emergency inter-settlement grain relief transfer dispatches and outcomes.

Implements Sections 026, 027, and 076 of the Mandate of Eternity specification:
- Logs `granary_transfer_logs` tracking emergency relief grain moved between
  granaries when local `granary_audit_logs` show shortfall or
  `granary_reserves` is empty.
- Reflects `climate_year_states` monsoon delays in delivery outcomes
  (`delivered`, `delayed`, `blocked`).
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE granary_transfer_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    quartermaster INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    grain_units INTEGER NOT NULL CHECK(grain_units>=1),
    outcome TEXT NOT NULL CHECK(outcome IN ('delivered','delayed','blocked'))
);
CREATE INDEX gtl_by_site_yr ON granary_transfer_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TransferSummary:
    """Compact summary of an emergency granary relief transfer."""
    grain_units: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_transfers(db, year, seed):
    from mandate_sim.economy.granary_reserves import _status_for
    # Reserve-to-reserve relief: only a donor's actual surplus is movable.
    rows = db.execute("""SELECT g.settlement,g.capacity,g.stock_units,s.x,s.y
        FROM granary_reserves g JOIN settlements s ON s.id=g.settlement
        WHERE (g.status IN ('low','empty') OR EXISTS(SELECT 1 FROM granary_audit_logs a
            WHERE a.settlement=g.settlement AND a.status='shortfall' AND a.year BETWEEN ?-1 AND ?))
        AND NOT EXISTS(SELECT 1 FROM granary_transfer_logs t WHERE t.settlement=g.settlement AND t.year=?)
        ORDER BY g.stock_units,g.settlement""", (year,year,year)).fetchall()
    for site,cap,stock,x,y in rows:
        qm = db.execute('SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=?-16 ORDER BY id LIMIT 1',(site,year)).fetchone()
        donor = db.execute("""SELECT g.settlement,g.capacity,g.stock_units FROM granary_reserves g JOIN settlements s ON s.id=g.settlement
            WHERE g.settlement<>? AND g.stock_units>g.capacity/2
            ORDER BY abs(s.x-?)+abs(s.y-?),g.settlement LIMIT 1""",(site,x,y)).fetchone()
        if not qm or not donor:
            continue
        origin,donor_cap,donor_stock=donor
        rng=rng_for(seed,'granary-xfer',site,year)
        grain=min(cap-stock,donor_stock-donor_cap//2,18+rng.randrange(26))
        if grain<=0:
            continue
        weather_bad=db.execute("SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime IN ('monsoon','frost')",(site,year)).fetchone()
        roll=rng.randrange(100)
        outcome='blocked' if weather_bad and roll<28 else 'delayed' if weather_bad or roll<22 else 'delivered'
        if outcome=='delivered':
            for sid,capacity,balance,delta,kind in ((origin,donor_cap,donor_stock,-grain,'transfer_out'),(site,cap,stock,grain,'transfer_in')):
                after=balance+delta
                db.execute('UPDATE granary_reserves SET stock_units=?,status=?,updated_year=? WHERE settlement=?',(after,_status_for(after,capacity),year,sid))
                db.execute('INSERT INTO granary_movements(settlement,year,kind,units,stock_after) VALUES(?,?,?,?,?)',(sid,year,kind,grain,after))
        tid=db.execute('INSERT INTO granary_transfer_logs(settlement,quartermaster,year,grain_units,outcome) VALUES(?,?,?,?,?)',(site,qm[0],year,grain,outcome)).lastrowid
        db.execute('INSERT INTO granary_transfer_sources VALUES(?,?)',(tid,origin))


def step(world, year):
    if not rules.get(world.db, 'granary-transfers-enabled'):
        return
    _step_transfers(world.db, year, world.seed)


def inspect(db, page=1):
    """Display emergency granary relief transfers and outcomes."""
    for tid, site_id, pid, yr, grain, out in page_rows(
        db,
        '''SELECT id,settlement,quartermaster,year,grain_units,outcome
           FROM granary_transfer_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'GrainXfer #{tid} | site #{site_id} qm #{pid} yr {yr} | '
            f'grain={grain} ({out})'
        )
