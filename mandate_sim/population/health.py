"""Abstract illness episodes and regional public-health records."""

from dataclasses import dataclass
import random

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE illness_episodes(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    origin INTEGER NOT NULL REFERENCES settlements(id), illness TEXT NOT NULL,
    began INTEGER NOT NULL, resolved INTEGER, outcome TEXT,
    UNIQUE(person,illness,began)
);
CREATE UNIQUE INDEX active_illness ON illness_episodes(person) WHERE resolved IS NULL;
CREATE INDEX last_illness_recovery ON illness_episodes(person,illness,resolved);
CREATE TABLE health_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    illness TEXT NOT NULL, new_cases INTEGER NOT NULL, recovered INTEGER NOT NULL, deaths INTEGER NOT NULL,
    PRIMARY KEY(settlement,year,illness)
);
"""


@dataclass(frozen=True)
class Illness:
    """Illness data and behavior."""
    name: str
    exposure: int
    severity: int
    immunity: int


ILLNESSES = (
    Illness('marsh fever', 340, 350, 7),
    Illness('winter ague', 630, 150, 4),
    Illness('ash sickness', 240, 570, 12),
)


def seed_pressure(db, year, salt):
    """Estimate local exposure from existing cases and occasional bad years."""
    recent = {(sid, illness): number for sid, illness, number in db.execute('''SELECT p.home,e.illness,count(*)
        FROM illness_episodes e JOIN people p ON p.id=e.person
        WHERE e.resolved IS NULL AND p.death IS NULL GROUP BY p.home,e.illness''')}
    towns = {(x, y): (sid, pop, shortage, moisture) for sid, x, y, pop, shortage, moisture in db.execute(
        '''SELECT
            s.id,
            s.x,
            s.y,
            s.population,
            s.shortage,
            c.moisture
        FROM settlements s
        JOIN town_climate c ON c.settlement=s.id ORDER BY s.id''')}
    rng = random.Random(salt ^ 852791)
    pressures = []
    for (x, y), (sid, population, shortage, moisture) in towns.items():
        if not population:
            continue
        for illness in ILLNESSES:
            local = recent.get((sid, illness.name), 0)
            near = sum(recent.get((towns[pos][0], illness.name), 0)
                       for pos in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)) if pos in towns)
            pressure = min(1400, (local * 8500 + near * 300) // max(10, population))
            risk = 52 if shortage else 125
            if illness.name == 'marsh fever' and moisture >= 75:
                risk = max(20, risk // 2)
            if rng.randrange(risk) == 0:
                pressure += illness.exposure
                record(db, year, 'outbreak', None,
                       f'{illness.name.capitalize()} reported in settlement #{sid}')
            if pressure:
                pressures.append((sid, illness, pressure))
    return pressures


def resolve(db, year, salt):
    """Resolve.

    Parameters: db, year, salt.
    """
    outcomes = {}
    deaths = 0
    if not db.execute('SELECT 1 FROM illness_episodes WHERE resolved IS NULL LIMIT 1').fetchone():
        return deaths, outcomes
    for illness in ILLNESSES:
        resolved = db.execute('''UPDATE illness_episodes AS episode
            SET resolved=?,outcome=CASE
                WHEN p.death IS NOT NULL THEN 'died of other causes'
                WHEN (p.id*95713+?*31337)%10000 <
                    max(12,?+s.shortage*650/max(1,s.population)-i.healers*6000/max(1,s.population)
                        -85*(c.policy='clinics')-coalesce(f.healing,0)-8*coalesce((SELECT max(b.strength)
                            FROM rite_blessings b WHERE b.settlement=s.id AND b.kind='healing'
                            AND b.began<episode.began+1 AND b.expires>=episode.began+1),0))
                    * CASE WHEN ?-p.birth<7 OR ?-p.birth>65 THEN 2 ELSE 1 END
                    * CASE WHEN EXISTS (SELECT 1 FROM treatments t WHERE t.episode=episode.id)
                        THEN 60 ELSE 100 END / 100 / (1+p.realm) THEN 'died'
                ELSE 'recovered' END
            FROM people p JOIN settlements s ON s.id=p.home
                JOIN harvest_inputs i ON i.settlement=s.id
                JOIN councils c ON c.settlement=s.id
                LEFT JOIN formation_years f ON f.settlement=s.id AND f.year=?
            WHERE episode.resolved IS NULL AND episode.illness=? AND episode.person=p.id
            RETURNING person,origin,outcome''', (year, salt, illness.severity, year, year, year, illness.name)).fetchall()
        victims = []
        for person, origin, outcome in resolved:
            totals = outcomes.setdefault((origin, illness.name), [0, 0, 0])
            if outcome == 'died':
                totals[2] += 1
                victims.append((person,))
            elif outcome == 'recovered':
                totals[1] += 1
        db.executemany('UPDATE people SET death=? WHERE id=?', ((year, pid) for (pid,) in victims))
        db.executemany('INSERT INTO events(year,kind,person,detail) VALUES(?,\'death\',?,?)',
                       ((year, pid, illness.name) for (pid,) in victims))
        if victims and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='dependency_versions'"
        ).fetchone():
            from mandate_sim.runtime import dependencies, scheduler
            tick = scheduler.year_tick(year)
            for (pid,) in victims:
                dependencies.publish(db, 'person', pid, tick, 'worker died')
        deaths += len(victims)
    return deaths, outcomes


def expose(db, year, salt, pressures, outcomes):
    """Expose.

    Parameters: db, year, salt, pressures, outcomes.
    """
    for sid, illness, pressure in pressures:
        new = db.execute('''INSERT INTO illness_episodes(person,origin,illness,began)
            SELECT p.id,p.home,?,? FROM people p WHERE p.home=? AND p.death IS NULL
            AND (p.id*43399+?*65537)%10000 <
                ? * CASE WHEN ?-p.birth<8 OR ?-p.birth>60 THEN 2 ELSE 1 END / (1+p.realm)
            AND NOT EXISTS (SELECT 1 FROM illness_episodes e WHERE e.person=p.id
                AND (e.resolved IS NULL OR (e.illness=? AND e.resolved>=?)))
            AND NOT EXISTS (SELECT 1 FROM clinical_followups f JOIN illness_episodes e ON e.id=f.episode
                WHERE e.person=p.id AND e.illness=? AND f.protected_until>=?)
            ORDER BY p.id''',
                         (illness.name, year, sid, salt, pressure, year, year, illness.name, year - illness.immunity,
                          illness.name, year)).rowcount
        if new:
            outcomes.setdefault((sid, illness.name), [0, 0, 0])[0] += new


def step(db, year, salt):
    """Step.

    Parameters: db, year, salt.
    """
    pressure = seed_pressure(db, year, salt)
    deaths, outcomes = resolve(db, year, salt)
    expose(db, year, salt, pressure, outcomes)
    db.executemany('INSERT INTO health_years VALUES(?,?,?,?,?,?)',
                   ((origin, year, illness, *counts) for (origin, illness), counts in sorted(outcomes.items())))
    return deaths


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    if not db.execute('SELECT 1 FROM settlements WHERE id=?', (sid,)).fetchone():
        print('No such settlement.')
        return
    histories = db.execute('''SELECT
        year,
        illness,
        new_cases,
        recovered,
        deaths
    FROM health_years
        WHERE settlement=? ORDER BY year DESC,illness LIMIT 25''', (sid,)).fetchall()
    if not histories:
        print('No illness reports for this settlement.')
    for year, illness, cases, recovered, deaths in histories:
        print(
            f'Year {year} | {illness} | {cases:,} new cases | {recovered:,} recoveries | {deaths:,} deaths')


def inspect_person(db, pid):
    """Inspect person.

    Parameters: db, pid.
    """
    for illness, began, resolved, outcome, treated, settlement, healer in db.execute('''SELECT
        e.illness,
        e.began,
        e.resolved,
        e.outcome,
        t.year,
        t.settlement,
        t.healer
    FROM illness_episodes e
            LEFT JOIN treatments t ON t.episode=e.id WHERE e.person=? ORDER BY e.began DESC LIMIT 10''', (pid,)):
        print(f'Illness: {illness}, began {began}' +
              (f', {outcome} in {resolved}' if resolved is not None else ', ongoing'))
        if treated is not None:
            healer_label = f'#{healer}' if healer is not None else 'unrecorded healer'
            print(f'  Treated in {treated} at settlement #{settlement} by healer {healer_label}')
