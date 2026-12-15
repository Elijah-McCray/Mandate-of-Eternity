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


def withdraw(db,person,channel,units,floor=0,healthy=False):
    if type(units) is not int or units<0 or floor<0:
        raise ValueError('Invalid energy withdrawal')
    return db.execute("""UPDATE qi_channels SET reserve=reserve-?
        WHERE person=? AND channel=? AND reserve>=? AND (?=0 OR injury<15)""",
        (units,person,channel,units+floor,int(healthy))).rowcount==1


def deposit(db,person,channel,units):
    if type(units) is not int or units<0:
        raise ValueError('Invalid energy deposit')
    return db.execute("""UPDATE qi_channels SET reserve=reserve+? WHERE person=? AND channel=?
        AND reserve+?<=min(100,10+depth*11+5*(SELECT realm FROM people WHERE id=?))""",
        (units,person,channel,units,person)).rowcount==1


def inspect(db,person,page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    rows=db.execute("""SELECT year,channel,kind,reference,units FROM energy_movements WHERE person=?
        ORDER BY year DESC,kind,reference DESC LIMIT 16 OFFSET ?""",(person,(page-1)*15)).fetchall()
    for year,channel,kind,reference,units in rows[:15]:
        print(f'{year} | {channel} | {kind} #{reference} | {units:+d}')
    if len(rows)>15:
        print(f'More energy records on page {page+1}.')

