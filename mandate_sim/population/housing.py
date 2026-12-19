"""Residential construction, upkeep, and lodging limits separate from farm output."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE TABLE housing_projects(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    sponsor INTEGER NOT NULL REFERENCES people(id), style TEXT NOT NULL,
    opened INTEGER NOT NULL, due INTEGER NOT NULL, beds INTEGER NOT NULL CHECK(beds>0),
    wood INTEGER NOT NULL CHECK(wood>0), tools INTEGER NOT NULL CHECK(tools>0),
    funds INTEGER NOT NULL CHECK(funds>0), finished INTEGER, condition INTEGER NOT NULL DEFAULT 0,
    closed INTEGER, CHECK(condition BETWEEN 0 AND 100)
);
CREATE UNIQUE INDEX pending_housing ON housing_projects(settlement) WHERE finished IS NULL;
CREATE INDEX town_housing ON housing_projects(settlement,finished) WHERE closed IS NULL;
CREATE TABLE housing_services(
    project INTEGER NOT NULL REFERENCES housing_projects(id), year INTEGER NOT NULL,
    wood INTEGER NOT NULL CHECK(wood>=0), funds INTEGER NOT NULL CHECK(funds>=0),
    damage INTEGER NOT NULL CHECK(damage>=0), condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    PRIMARY KEY(project,year)
);
CREATE VIEW settlement_lodging AS
    SELECT s.id settlement,
        s.capacity*95/100+coalesce(sum(h.beds*h.condition/100),0) beds,
        coalesce(sum(h.beds*h.condition/100),0) public_beds
    FROM settlements s LEFT JOIN housing_projects h ON h.settlement=s.id
         AND h.finished IS NOT NULL AND h.closed IS NULL
    GROUP BY s.id;
"""


@dataclass(frozen=True)
class Design:
    """Design data and behavior."""
    style: str
    years: int
    timber: int
    tools: int
    funds: int
    resilient_to: str


RAISED = Design('raised cottages', 2, 8, 4, 15, 'flood')
STONE = Design('stone terraces', 3, 5, 7, 19, 'wildfire')
COURT = Design('courtyard homes', 2, 7, 4, 13, 'cold snap')
DESIGNS = {choice.style: choice for choice in (RAISED, STONE, COURT)}


def select_design(terrain):
    """Select design.

    Parameters: terrain.
    """
    if terrain in ('river valley', 'wetland'):
        return RAISED
    if terrain in ('forest', 'highland'):
        return STONE
    return COURT


def commission(db, year):
    """Commission.

    Parameters: db, year.
    """
    towns = db.execute('''SELECT
        s.id,
        s.terrain,
        s.capacity,
        s.population,
        c.leader
    FROM settlements s JOIN settlement_lodging h ON h.settlement=s.id
        JOIN councils c ON c.settlement=s.id JOIN settlement_economy e ON e.settlement=s.id
        WHERE s.shortage=0 AND s.population>=140 AND s.population*100>=h.beds*86
          AND e.infrastructure>=6 AND c.leader IS NOT NULL AND (s.id+?)%3=0
          AND h.public_beds<s.capacity/5
          AND NOT EXISTS (SELECT 1 FROM housing_projects p WHERE p.settlement=s.id AND p.finished IS NULL)
          AND NOT EXISTS (SELECT 1 FROM disasters d WHERE d.settlement=s.id AND d.resolved IS NULL)
        ORDER BY s.id''', (year,)).fetchall()
    for sid, terrain, capacity, population, leader in towns:
        design = select_design(terrain)
        beds = min(100, max(14, min(capacity // 11, population // 7)))
        scale = 1 + beds // 40
        wood, tools, funds = design.timber * scale, design.tools * scale, design.funds * scale
        balance = db.execute(
            'SELECT treasury,tools FROM settlement_economy WHERE settlement=?', (sid,)).fetchone()
        if balance[0] < funds + 12 or balance[1] < tools or not adjust(db, sid, 'wood', -wood):
            continue
        db.execute('UPDATE settlement_economy SET treasury=treasury-?,tools=tools-? WHERE settlement=?',
                   (funds, tools, sid))
        identity = db.execute('''INSERT INTO housing_projects(settlement,sponsor,style,opened,due,beds,wood,tools,funds)
            VALUES(?,?,?,?,?,?,?,?,?)''', (sid, leader, design.style, year, year + design.years, beds, wood, tools, funds)).lastrowid
        record(db, year, 'housing_commissioned', leader,
               f'Settlement #{sid} commissioned {design.style} #{identity}')


def complete(db, year):
    """Complete.

    Parameters: db, year.
    """
    db.execute('''UPDATE housing_projects SET due=due+1 WHERE finished IS NULL AND due<=?
        AND EXISTS (SELECT 1 FROM disasters d WHERE d.settlement=housing_projects.settlement
            AND d.resolved IS NULL AND d.kind IN ('flood','wildfire'))''', (year,))
    opened = db.execute('''UPDATE housing_projects SET finished=?,condition=100
        WHERE due<=? AND finished IS NULL RETURNING id,settlement,sponsor,beds''', (year, year)).fetchall()
    for identity, sid, sponsor, beds in opened:
        record(db, year, 'housing_opened', sponsor,
               f'Settlement #{sid} opened housing project #{identity} with {beds} beds')


def sustain(db, year):
    """Sustain.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT h.id,h.settlement,h.style,h.condition,s.shortage,d.kind,coalesce(d.intensity,0)
        FROM housing_projects h JOIN settlements s ON s.id=h.settlement
        LEFT JOIN disasters d ON d.settlement=h.settlement AND d.resolved IS NULL
        WHERE h.finished<? AND h.closed IS NULL ORDER BY h.id''', (year,)).fetchall()
    for identity, sid, style, condition, shortage, hazard, intensity in rows:
        damage = intensity // 8 if hazard in ('flood', 'wildfire') else 0
        if hazard == DESIGNS[style].resilient_to:
            damage //= 3
        state = max(0, condition - 2 - damage)
        wood = funds = 0
        if not shortage and not damage and state < 70 and (identity + year) % 3 == 0:
            treasury = db.execute(
                'SELECT treasury FROM settlement_economy WHERE settlement=?', (sid,)).fetchone()[0]
            if treasury >= 12 and adjust(db, sid, 'wood', -2):
                wood, funds = 2, 5
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (funds, sid))
                state = min(100, state + 22)
        db.execute('UPDATE housing_projects SET condition=?,closed=? WHERE id=?',
                   (state, None if state else year, identity))
        if wood or damage:
            db.execute('INSERT INTO housing_services VALUES(?,?,?,?,?,?)',
                       (identity, year, wood, funds, damage, state))
        if not state:
            record(db, year, 'housing_closed', None,
                   f'Settlement #{sid} closed housing project #{identity}')


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    totals = db.execute(
        'SELECT beds,public_beds FROM settlement_lodging WHERE settlement=?', (sid,)).fetchone()
    if totals is None:
        print(f'Settlement #{sid} was not found.')
        return
    print(f'Lodging capacity {totals[0]:,} | public housing provides {totals[1]:,}')
    for identity, style, due, beds, finished, condition, closed in db.execute('''SELECT
        id,
        style,
        due,
        beds,
        finished,
        condition,
        closed
    FROM housing_projects WHERE settlement=? ORDER BY opened DESC,id DESC LIMIT 20''', (sid,)):
        status = f'closed in {closed}' if closed is not None else f'condition {condition}/100' if finished is not None else f'due {due}'
        print(f'Project #{identity} | {style} | {beds} beds at full condition | {status}')
