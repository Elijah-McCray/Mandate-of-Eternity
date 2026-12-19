"""Shared guarded channel accounting and read-only energy provenance."""
from mandate_sim.runtime.scheduler import DAYS_PER_YEAR

SCHEMA = f"""
CREATE VIEW energy_movements AS
    SELECT e.person,e.channel,cast(w.started/{DAYS_PER_YEAR} AS INTEGER) year,'work reserved' kind,
           e.work reference,-e.quantity units FROM channel_escrow e JOIN work_orders w ON w.id=e.work
    UNION ALL SELECT e.person,e.channel,cast(e.released/{DAYS_PER_YEAR} AS INTEGER),'work returned',e.work,e.returned
        FROM channel_escrow e WHERE e.returned>0
    UNION ALL SELECT giver,outlet,year,'obligation sent',obligation,-amount FROM reserve_transfers
    UNION ALL SELECT recipient,inlet,year,'obligation received',obligation,amount FROM reserve_transfers
    UNION ALL SELECT person,channel,year,'inner world transfer',person,-transferred FROM inner_world_years
        WHERE transferred>0 AND channel IS NOT NULL;
"""


USE_SCHEMA = """
CREATE TABLE channel_expenditure(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL, channel TEXT NOT NULL,
    year INTEGER NOT NULL, purpose TEXT NOT NULL, opening INTEGER NOT NULL,
    units INTEGER NOT NULL CHECK(units>0 AND units<=opening),
    FOREIGN KEY(person,channel) REFERENCES qi_channels(person,channel),
    UNIQUE(person,channel,year,purpose)
);
CREATE INDEX channel_expenditure_history ON channel_expenditure(person,year DESC,id DESC);
CREATE VIEW all_energy_movements AS
    SELECT person,channel,year,kind,reference,units FROM energy_movements
    UNION ALL SELECT person,channel,year,purpose,id,-units FROM channel_expenditure
    UNION ALL SELECT person,destination,year,use_kind,id,retained FROM ambient_exchanges
        WHERE use_kind IN ('channel opening','channel refinement') AND retained>0;
"""


def spend(db, year, person, purpose, requested, *, floor=0, partial=False):
    """Spend.

    Parameters: db, year, person, purpose, requested, floor, partial.
    """
    if type(requested) is not int or requested < 0 or type(floor) is not int or floor < 0:
        raise ValueError('Invalid channel expenditure')
    if not requested:
        return 0
    rows = db.execute("""SELECT
        channel,
        reserve
    FROM qi_channels
        WHERE person=? AND injury<15 AND reserve>? ORDER BY reserve DESC,channel""",
                      (person, floor)).fetchall()
    available = sum(stock - floor for _, stock in rows)
    if available < requested and not partial:
        return 0
    remaining = min(requested, available)
    paid = 0
    for channel, stock in rows:
        if not remaining:
            break
        debit = min(remaining, stock - floor)
        if not withdraw(db, person, channel, debit, floor, healthy=True):
            raise ValueError('Channel changed during expenditure')
        db.execute("""INSERT INTO channel_expenditure(person,channel,year,purpose,opening,units)
            VALUES(?,?,?,?,?,?)""", (person, channel, year, purpose, stock, debit))
        paid += debit
        remaining -= debit
    return paid


def withdraw(db, person, channel, units, floor=0, healthy=False):
    """Withdraw.

    Parameters: db, person, channel, units, floor, healthy.
    """
    if type(units) is not int or units < 0 or floor < 0:
        raise ValueError('Invalid energy withdrawal')
    return db.execute("""UPDATE qi_channels SET reserve=reserve-?
        WHERE person=? AND channel=? AND reserve>=? AND (?=0 OR injury<15)""",
                      (units, person, channel, units + floor, int(healthy))).rowcount == 1


def limit(db, person, channel, depth, realm):
    """Limit.

    Parameters: db, person, channel, depth, realm.
    """
    from mandate_sim.cultivation import anatomy

    return min(100, 10 + depth * 11 + 5 * realm + anatomy.capacity(db, person, channel))


def deposit(db, person, channel, units):
    """Deposit.

    Parameters: db, person, channel, units.
    """
    if type(units) is not int or units < 0:
        raise ValueError('Invalid energy deposit')
    row = db.execute("""SELECT
        q.depth,
        p.realm
    FROM qi_channels q JOIN people p ON p.id=q.person
        WHERE q.person=? AND q.channel=?""", (person, channel)).fetchone()
    if not row:
        return False
    capacity = limit(db, person, channel, *row)
    return db.execute("""UPDATE qi_channels SET reserve=reserve+? WHERE person=? AND channel=?
        AND reserve+?<=?""", (units, person, channel, units, capacity)).rowcount == 1


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        year,
        channel,
        kind,
        reference,
        units
    FROM all_energy_movements WHERE person=?
        ORDER BY year DESC,kind,reference DESC LIMIT 16 OFFSET ?""", (person, (page - 1) * 15)).fetchall()
    for year, channel, kind, reference, units in rows[:15]:
        print(f'{year} | {channel} | {kind} #{reference} | {units:+d}')
    if len(rows) > 15:
        print(f'More energy records on page {page+1}.')
