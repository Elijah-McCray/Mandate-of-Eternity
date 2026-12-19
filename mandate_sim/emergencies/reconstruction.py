"""Track outstanding disaster damage and pay for gradual rebuilding."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.emergencies.recovery_aid import request
from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE INDEX climate_disaster_damage ON climate_years(disaster,settlement,damage)
    WHERE disaster IS NOT NULL;
CREATE TABLE reconstruction_sites(
    disaster INTEGER PRIMARY KEY REFERENCES disasters(id),
    opened INTEGER NOT NULL, restored INTEGER NOT NULL DEFAULT 0 CHECK(restored>=0),
    finished INTEGER
);
CREATE INDEX active_reconstruction ON reconstruction_sites(opened,disaster) WHERE finished IS NULL;
CREATE TABLE reconstruction_work(
    disaster INTEGER NOT NULL REFERENCES reconstruction_sites(disaster), year INTEGER NOT NULL,
    units INTEGER NOT NULL CHECK(units>0), funds INTEGER NOT NULL CHECK(funds>0),
    wood INTEGER NOT NULL CHECK(wood>0), tools INTEGER NOT NULL CHECK(tools>0),
    PRIMARY KEY(disaster,year)
);
"""


@dataclass(frozen=True)
class RepairMaterials:
    """Repair materials data and behavior."""
    funds: int
    wood: int
    tools: int


MATERIALS = {
    'flood': RepairMaterials(3, 2, 1),
    'wildfire': RepairMaterials(2, 3, 1),
}


def open_sites(db, year):
    """Open sites.

    Parameters: db, year.
    """
    opened = db.execute('''INSERT INTO reconstruction_sites(disaster,opened)
        SELECT d.id,? FROM disasters d
        WHERE d.resolved=? AND EXISTS (
            SELECT 1 FROM climate_years c WHERE c.disaster=d.id AND c.settlement=d.settlement AND c.damage>0)
        ON CONFLICT(disaster) DO NOTHING RETURNING disaster''', (year, year)).fetchall()
    for (disaster,) in opened:
        record(db, year, 'reconstruction_opened', None,
               f'Recovery work began after disaster #{disaster}')


def active_sites(db):
    """Active sites.

    Parameters: db.
    """
    return db.execute('''SELECT r.disaster,d.settlement,d.kind,r.restored,sum(c.damage)
        FROM reconstruction_sites r JOIN disasters d ON d.id=r.disaster
        JOIN climate_years c ON c.disaster=d.id AND c.settlement=d.settlement
        WHERE r.finished IS NULL AND NOT EXISTS (
            SELECT 1 FROM disasters x WHERE x.settlement=d.settlement AND x.resolved IS NULL)
        GROUP BY r.disaster ORDER BY r.opened,r.disaster''').fetchall()


def repair_capacity(db, year, disaster, sid, material, remaining):
    """Repair capacity.

    Parameters: db, year, disaster, sid, material, remaining.
    """
    state = db.execute('''SELECT s.population,s.shortage,e.treasury,e.tools,coalesce(w.units,0),e.infrastructure
        FROM settlements s JOIN settlement_economy e ON e.settlement=s.id
        LEFT JOIN craft_stock w ON w.settlement=s.id AND w.product='wood'
        WHERE s.id=?''', (sid,)).fetchone()
    if state is None:
        return 0
    population, shortage, funds, tools, wood, infrastructure = state
    if population < 60 or shortage > 0:
        return 0
    target = min(remaining, 100 - infrastructure, 4, 1 + population //
                 250, max(0, funds - 6) // material.funds)
    supplies = request(db, year, disaster, sid, target, material, wood, tools)
    return min(target, supplies.for_repairs(material))


def rebuild(db, year, disaster, sid, kind, restored, damage):
    """Rebuild.

    Parameters: db, year, disaster, sid, kind, restored, damage.
    """
    material = MATERIALS[kind]
    units = repair_capacity(db, year, disaster, sid, material, damage - restored)
    if units <= 0:
        return False
    funds, wood, tools = units * material.funds, units * material.wood, units * material.tools
    if not adjust(db, sid, 'wood', -wood):
        return False
    db.execute('''UPDATE settlement_economy SET treasury=treasury-?,tools=tools-?,
        infrastructure=infrastructure+? WHERE settlement=?''', (funds, tools, units, sid))
    db.execute('INSERT INTO reconstruction_work VALUES(?,?,?,?,?,?)',
               (disaster, year, units, funds, wood, tools))
    finished = restored + units == damage
    db.execute('UPDATE reconstruction_sites SET restored=restored+?,finished=? WHERE disaster=?',
               (units, year if finished else None, disaster))
    if finished:
        record(db, year, 'reconstruction_finished', None,
               f'Settlement #{sid} restored {damage} infrastructure lost to disaster #{disaster}')
    return True


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    open_sites(db, year)
    worked = set()
    for disaster, sid, kind, restored, damage in active_sites(db):
        if sid not in worked and rebuild(db, year, disaster, sid, kind, restored, damage):
            worked.add(sid)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for disaster, kind, opened, restored, damage, finished in db.execute('''SELECT d.id,d.kind,
        r.opened,r.restored,sum(c.damage),r.finished FROM reconstruction_sites r
        JOIN disasters d ON d.id=r.disaster JOIN climate_years c ON c.disaster=d.id
        WHERE d.settlement=? AND c.settlement=d.settlement
        GROUP BY d.id ORDER BY r.opened DESC,d.id DESC LIMIT 20''', (sid,)):
        print(f'Disaster #{disaster} | {kind} | opened {opened} | repaired {restored}/{damage}' +
              (f' | finished {finished}' if finished is not None else ' | pending'))
