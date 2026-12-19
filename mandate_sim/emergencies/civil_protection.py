"""Town hazard defenses with durability, maintenance costs, and recorded protection."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society import news
from mandate_sim.emergencies.hazard_planning import priorities
from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE TABLE civil_defenses(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    kind TEXT NOT NULL, founded INTEGER NOT NULL, sponsor INTEGER REFERENCES people(id),
    condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100), retired INTEGER
);
CREATE UNIQUE INDEX operating_civil_defense ON civil_defenses(settlement,kind) WHERE retired IS NULL;
CREATE TABLE civil_defense_spending(
    defense INTEGER NOT NULL REFERENCES civil_defenses(id), year INTEGER NOT NULL,
    funds INTEGER NOT NULL CHECK(funds>=0), tools INTEGER NOT NULL CHECK(tools>=0),
    wood INTEGER NOT NULL CHECK(wood>=0), purpose TEXT NOT NULL,
    PRIMARY KEY(defense,year,purpose)
);
CREATE TABLE civil_defense_actions(
    defense INTEGER NOT NULL REFERENCES civil_defenses(id), disaster INTEGER NOT NULL REFERENCES disasters(id),
    year INTEGER NOT NULL, prevented INTEGER NOT NULL CHECK(prevented>=0),
    PRIMARY KEY(defense,disaster,year)
);
"""


@dataclass(frozen=True)
class Defense:
    """Defense data and behavior."""
    name: str
    hazard: str
    cost: int
    tools: int
    wood: int
    terrains: tuple


DEFENSES = (
    Defense('river embankment', 'flood', 16, 6, 7, ('river valley', 'wetland')),
    Defense('storm woodbreak', 'wildfire', 10, 4, 6, ('forest',)),
    Defense('catchwater cistern', 'drought', 14, 5, 5, ('highland', 'grassland')),
    Defense('winter shelters', 'cold snap', 12, 4, 8, ('highland', 'forest')),
)
CATALOG = {item.name: item for item in DEFENSES}
HAZARDS = {item.hazard: item for item in DEFENSES}


def procure(db, sid, cost, tools, wood):
    """Procure.

    Parameters: db, sid, cost, tools, wood.
    """
    row = db.execute(
        'SELECT treasury,tools FROM settlement_economy WHERE settlement=?', (sid,)).fetchone()
    if row is None or row[0] < cost or row[1] < tools or not adjust(db, sid, 'wood', -wood):
        return False
    db.execute(
        'UPDATE settlement_economy SET treasury=treasury-?,tools=tools-? WHERE settlement=?', (cost, tools, sid))
    return True


def choose(db, sid, terrain, year):
    """Choose.

    Parameters: db, sid, terrain, year.
    """
    covered = {kind for (kind,) in db.execute(
        'SELECT kind FROM civil_defenses WHERE settlement=? AND retired IS NULL', (sid,))}
    scores = priorities(db, sid, year)
    forecast, conditions = forecast_signal(db, sid, year + 1)
    recent = dict(db.execute('''SELECT kind,sum(intensity) FROM disasters WHERE settlement=? AND began>=?
        GROUP BY kind''', (sid, year - 8)))
    effective = {kind: max(scores.get(kind, 0), forecast.get(kind, 0)) for kind in HAZARDS}
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='town_news'"
    ).fetchone():
        from mandate_sim.society import news
        for _, subject, headline, origin, _, conf, _ in news.local_loss_awareness(db, sid, year, min_confidence=50):
            if origin == sid or subject != 'hazard':
                continue
            low = headline.lower()
            for kind in HAZARDS:
                if kind in low:
                    effective[kind] = max(effective[kind], min(70, conf))
    options = [item for item in DEFENSES if item.name not in covered and
               (terrain in item.terrains or recent.get(item.hazard, 0) >= 65 or effective[item.hazard] >= 65)]
    return max(options, key=lambda item: (effective[item.hazard], recent.get(item.hazard, 0), -item.cost, item.name),
               default=None)


def forecast_signal(db, sid, target_year):
    """Forecast signal.

    Parameters: db, sid, target_year.
    """
    row = db.execute('''SELECT
        expected_moisture,
        expected_temperature,
        confidence
    FROM sky_forecasts
        WHERE settlement=? AND target_year=? AND resolved IS NULL''', (sid, target_year)).fetchone()
    if row is None or row[2] < 55:
        return {}, None
    moisture, temperature, confidence = row
    raw = {
        'flood': max(0, moisture - 72) * 2,
        'drought': max(0, 42 - moisture) * 2,
        'cold snap': max(0, 30 - temperature) * 2,
        'wildfire': max(0, temperature - 65) + max(0, 52 - moisture),
    }
    return {kind: risk * confidence // 100 for kind, risk in raw.items()}, row


def build(db, year):
    """Build.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT
        s.id,
        s.terrain,
        c.leader,
        e.infrastructure
    FROM settlements s
        JOIN councils c ON c.settlement=s.id JOIN settlement_economy e ON e.settlement=s.id
        WHERE s.population>=160 AND s.shortage=0 AND c.leader IS NOT NULL AND e.infrastructure>=8
          AND (s.id+?)%4=0 AND (SELECT count(*) FROM civil_defenses d
              WHERE d.settlement=s.id AND d.retired IS NULL)<2 ORDER BY s.id''', (year,)).fetchall()
    for sid, terrain, leader, works in candidates:
        item = choose(db, sid, terrain, year)
        if not item or not procure(db, sid, item.cost, item.tools, item.wood):
            continue
        identity = db.execute('''INSERT INTO civil_defenses(settlement,kind,founded,sponsor,condition)
            VALUES(?,?,?,?,?)''', (sid, item.name, year, leader, min(90, 62 + works // 3))).lastrowid
        db.execute("INSERT INTO civil_defense_spending VALUES(?,?,?,?,?,'construction')",
                   (identity, year, item.cost, item.tools, item.wood))
        forecast, conditions = forecast_signal(db, sid, year + 1)
        if conditions and forecast.get(item.hazard, 0) > 0:
            moisture, temperature, confidence = conditions
            historical = priorities(db, sid, year).get(item.hazard, 0)
            if forecast[item.hazard] >= historical:
                db.execute('''INSERT INTO forecast_defense_decisions VALUES(?,?,?,?,?,?,?,?)''',
                           (identity, sid, year + 1, item.hazard, confidence, moisture, temperature,
                            forecast[item.hazard]))
        record(db, year, 'civil_defense_opened', leader,
               f'Built {item.name} #{identity} in settlement #{sid}')


def service(db, year):
    """Service.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity
    for identity, home, kind, condition, shortage in db.execute('''SELECT
        d.id,
        d.settlement,
        d.kind,
        d.condition,
        s.shortage
    FROM civil_defenses d JOIN settlements s ON s.id=d.settlement WHERE d.retired IS NULL
          AND d.founded<? ORDER BY d.id''', (year,)).fetchall():
        state = max(0, condition - 3 - int(shortage > 0))
        candidates = [row[0] for row in db.execute('''SELECT p.id FROM people p
            JOIN professions f ON f.person=p.id
            WHERE p.home=? AND f.profession IN ('artisan','miner') AND p.death IS NULL
            ORDER BY p.id''', (home,))]
        slots = labor_capacity.service_slots(db, year, candidates,
                                             'civil defense maintenance', 10)
        if state < 58 and (identity + year) % 3 == 0 and slots and procure(db, home, 4, 1, 2):
            worker = slots[0]
            labor_capacity.record_service(db, year, worker,
                                          'civil defense maintenance', 'defense',
                                          identity, paid=True)
            state = min(100, state + 17)
            db.execute(
                "INSERT INTO civil_defense_spending VALUES(?,?,4,1,2,'maintenance')", (identity, year))
            db.execute('''INSERT INTO events(year,kind,person,detail)
                VALUES(?,?,?,?)''', (year, 'civil_defense_maintenance', worker,
                                     f'Worker #{worker} maintained defense #{identity}'))
        db.execute('UPDATE civil_defenses SET condition=?,retired=? WHERE id=?',
                   (state, None if state else year, identity))
        if not state:
            detail = f'{kind} #{identity} failed in settlement #{home}; local notice posted'
            event = record(db, year, 'civil_defense_failed', None, detail)
            news.add_notice(db, year, home, 'public works', detail, event=event, lifetime=5)


def protect(db, year, home, disaster, kind, intensity):
    """Protect.

    Parameters: db, year, home, disaster, kind, intensity.
    """
    descriptor = HAZARDS.get(kind)
    if descriptor is None:
        return 0
    state = db.execute('''SELECT
        id,
        condition
    FROM civil_defenses WHERE settlement=? AND kind=?
        AND retired IS NULL AND founded<?''', (home, descriptor.name, year)).fetchone()
    if state is None:
        return 0
    identity, condition = state
    prevented = min(13, intensity // 3, (intensity + 10) * condition // 430)
    if not prevented:
        return 0
    remaining = max(0, condition - max(3, intensity // 13))
    db.execute('UPDATE civil_defenses SET condition=?,retired=? WHERE id=?',
               (remaining, None if remaining else year, identity))
    db.execute('INSERT INTO civil_defense_actions VALUES(?,?,?,?)',
               (identity, disaster, year, prevented))
    return prevented


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for identity, name, opened, condition, closed in db.execute('''SELECT
        id,
        kind,
        founded,
        condition,
        retired
    FROM civil_defenses WHERE settlement=? ORDER BY founded DESC,id DESC LIMIT 20''', (sid,)):
        print(f'Defense #{identity} | {name} | built {opened} | condition {condition}' +
              (f' | retired {closed}' if closed is not None else ''))
        basis = db.execute('''SELECT
            target_year,
            confidence,
            expected_moisture,
            expected_temperature,
            risk_score
        FROM forecast_defense_decisions WHERE defense=?''', (identity,)).fetchone()
        if basis:
            target, confidence, moisture, temperature, risk = basis
            print(f'  Planned from year {target} forecast ({confidence}% confidence): '
                  f'moisture {moisture}, temperature {temperature}, risk score {risk}')
    for year, defense, disaster, cost in db.execute('''SELECT
        a.year,
        a.defense,
        a.disaster,
        a.prevented
    FROM civil_defense_actions a JOIN civil_defenses d ON d.id=a.defense WHERE d.settlement=?
        ORDER BY a.year DESC,a.defense LIMIT 16''', (sid,)):
        print(f'  Year {year} | defense #{defense} mitigated disaster #{disaster} by {cost}')
