"""Town construction projects, maintenance, and explicit civic facilities."""

from dataclasses import dataclass

from mandate_sim.economy import civic_fittings, civic_repair_aid, civic_repair_priority, civic_repair_reserves

from mandate_sim.world.civilization import record
from mandate_sim.world import provenance
from mandate_sim.economy import project_labor
from mandate_sim.economy import construction_phases
from mandate_sim.economy import facility_history


SCHEMA = """
CREATE TABLE civic_projects(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    sponsor INTEGER NOT NULL REFERENCES people(id), building TEXT NOT NULL, started INTEGER NOT NULL,
    due INTEGER NOT NULL, ore INTEGER NOT NULL CHECK(ore>=0), tools INTEGER NOT NULL CHECK(tools>=0),
    funds INTEGER NOT NULL CHECK(funds>=0), completed INTEGER,
    state TEXT NOT NULL CHECK(state IN ('building','completed','cancelled'))
);
CREATE UNIQUE INDEX settlement_construction ON civic_projects(settlement) WHERE state='building';
CREATE INDEX projects_by_settlement ON civic_projects(settlement,started);
CREATE TABLE civic_facilities(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), building TEXT NOT NULL,
    project INTEGER NOT NULL UNIQUE REFERENCES civic_projects(id), opened INTEGER NOT NULL,
    condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100), closed INTEGER
);
CREATE UNIQUE INDEX open_civic_facility ON civic_facilities(settlement,building) WHERE closed IS NULL;
CREATE TABLE civic_maintenance(
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    coins INTEGER NOT NULL, tools INTEGER NOT NULL, restored INTEGER NOT NULL,
    PRIMARY KEY(facility,year)
);
"""


@dataclass(frozen=True)
class Blueprint:
    """Blueprint data and behavior."""
    name: str
    priority: str
    ore: int
    tools: int
    funds: int
    years: int


BLUEPRINTS = (
    Blueprint('Granary', 'granaries', 14, 24, 38, 2),
    Blueprint('Waystation', 'roads', 24, 20, 43, 3),
    Blueprint('Dispensary', 'clinics', 18, 19, 52, 3),
    Blueprint('Trade School', 'workshops', 25, 20, 62, 4),
    Blueprint('Civic Hall', 'roads', 20, 18, 45, 3),
)


def available(db, sid, building):
    """Available.

    Parameters: db, sid, building.
    """
    row = db.execute('''SELECT condition FROM civic_facilities WHERE settlement=? AND building=?
        AND closed IS NULL''', (sid, building)).fetchone()
    return row[0] if row else 0


def choose(db, sid, pop, priority):
    """Choose.

    Parameters: db, sid, pop, priority.
    """
    for descriptor in sorted(BLUEPRINTS, key=lambda item: item.priority != priority):
        if descriptor.name == 'Trade School' and pop < 150:
            continue
        if descriptor.name == 'Civic Hall' and pop < 120:
            continue
        if not available(db, sid, descriptor.name):
            return descriptor
    return None


def sponsor(db, year):
    """Sponsor.

    Parameters: db, year.
    """
    for sid, pid, priority, pop, works in db.execute('''SELECT
        s.id,
        c.leader,
        c.policy,
        s.population,
        e.infrastructure
    FROM settlements s JOIN councils c ON c.settlement=s.id
        JOIN settlement_economy e ON e.settlement=s.id JOIN people p ON p.id=c.leader
        WHERE p.death IS NULL AND p.home=s.id AND s.shortage=0 AND s.population>=85 AND e.infrastructure>=15
          AND (s.id+?)%4=0 AND NOT EXISTS (
            SELECT 1 FROM civic_projects x WHERE x.settlement=s.id AND x.state='building')
        ORDER BY s.id''', (year,)).fetchall():
        project = choose(db, sid, pop, priority)
        if not project:
            continue
        funds = project.funds + pop // 80
        fee = db.execute('''UPDATE settlement_economy SET treasury=treasury-?,ore=ore-?,tools=tools-?
            WHERE settlement=? AND treasury>=? AND ore>=? AND tools>=?''',
                         (funds, project.ore, project.tools, sid, funds, project.ore, project.tools)).rowcount
        if not fee:
            continue
        lead = max(2, project.years - int(works >= 75))
        identity = db.execute('''INSERT INTO civic_projects(settlement,sponsor,building,started,due,ore,tools,funds,state)
            VALUES(?,?,?,?,?,?,?,?,'building')''',
                              (sid, pid, project.name, year, year + lead, project.ore, project.tools, funds)).lastrowid
        petition = db.execute('''SELECT p.response_event FROM resident_petitions p
            JOIN petition_implementations i ON i.petition=p.id WHERE p.settlement=? AND p.policy=?
            AND p.response='accepted' AND i.applied=1 AND p.effective_until>?
            ORDER BY p.decided DESC,p.id DESC LIMIT 1''', (sid, project.priority, year)).fetchone()
        event = provenance.record_after(db, year, 'civic_project_started', pid,
                                        f'Began {project.name} project #{identity} in settlement #{sid}',
                                        ((petition[0], 'petition priority'),) if petition else ())
        db.execute('INSERT INTO construction_events VALUES(?,?,\'started\')', (identity, event))


def complete(db, year):
    """Complete.

    Parameters: db, year.
    """
    for project, sid, pid, building, started, ore, tools, funds, shortage, pop, damage in db.execute('''SELECT
        p.id,p.settlement,p.sponsor,p.building,p.started,p.ore,p.tools,p.funds,s.shortage,s.population,
        coalesce(y.damage,0) FROM civic_projects p JOIN settlements s ON s.id=p.settlement
        LEFT JOIN climate_years y ON y.settlement=s.id AND y.year=?
        WHERE p.state='building' AND p.due<=? ORDER BY p.id''', (year, year)).fetchall():
        progress = db.execute(
            'SELECT progress FROM construction_sites WHERE project=?', (project,)).fetchone()[0]
        if shortage > pop // 8 or damage >= 4 or progress < 100:
            if year - started <= 7:
                db.execute('UPDATE civic_projects SET due=? WHERE id=?', (year + 1, project))
            else:
                project_labor.close(db, project, sid, funds)
                construction_phases.abandon(db, project, sid)
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (funds // 3, sid))
                db.execute(
                    "UPDATE civic_projects SET state='cancelled',completed=? WHERE id=?", (year, project))
                construction_phases.record_stage(db, project, year, 'civic_project_cancelled', pid,
                                                 f'Cancelled {building} project #{project}', 'abandoned')
            continue
        project_labor.close(db, project, sid, funds)
        construction_phases.complete(db, project)
        db.execute('''INSERT INTO civic_facilities(settlement,building,project,opened,condition)
            VALUES(?,?,?,?,100)''', (sid, building, project, year))
        db.execute("UPDATE civic_projects SET state='completed',completed=? WHERE id=?", (year, project))
        construction_phases.record_stage(db, project, year, 'civic_facility_opened', pid,
                                         f'Opened {building} in settlement #{sid}', 'completed')


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    for item in civic_repair_priority.ranked(db, year):
        facility, sid, building = item.facility, item.town, item.building
        state = item.condition
        outcome = None
        if 10 <= state < 72:
            fixed = db.execute('''UPDATE settlement_economy SET tools=tools-4,treasury=treasury-10
                WHERE settlement=? AND tools>=4 AND treasury>=10''', (sid,)).rowcount
            if fixed:
                recovered = min(100 - state, 33)
                db.execute('INSERT INTO civic_maintenance VALUES(?,?,10,4,?)',
                           (facility, year, recovered))
                state += recovered
                outcome = 'standard'
            else:
                recovered = civic_repair_reserves.repair(
                    db, year, facility, sid, state, item.priority)
                state += recovered
                outcome = 'reserve' if recovered else 'deferred'
        facility_history.change(db, facility, year, state,
                                f'weather wear and maintenance: {outcome or "unfunded wear"}')
        if not state:
            outcome = 'closed'
        if outcome is not None:
            civic_repair_priority.note(db, year, item, outcome, state)


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    construction_phases.advance(db, year)
    civic_fittings.settle(db, year)
    complete(db, year)
    maintain(db, year)
    sponsor(db, year)
    civic_fittings.request(db, year)
    civic_repair_reserves.stock(db, year)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    rows = db.execute('''SELECT
        building,
        condition,
        opened,
        closed
    FROM civic_facilities
        WHERE settlement=? ORDER BY opened DESC,id DESC LIMIT 25''', (sid,)).fetchall()
    for label, state, opened, closed in rows:
        print(f'{label} | built year {opened} | ' +
              (f'closed year {closed}' if closed is not None else f'condition {state}/100'))
    for pid, label, year, due, state in db.execute('''SELECT
        id,
        building,
        started,
        due,
        state
    FROM civic_projects
            WHERE settlement=? ORDER BY started DESC,id DESC LIMIT 15''', (sid,)):
        print(f'Project #{pid} | {label} | began {year} | {state}' +
              (f' | due {due}' if state == 'building' else ''))

    civic_fittings.inspect(db, sid)
    civic_repair_reserves.inspect(db, sid)
    civic_repair_priority.inspect(db, sid)
    civic_repair_aid.inspect(db, sid)
