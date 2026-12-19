"""Local surveys that turn recent weather and disaster losses into defense priorities."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE INDEX town_disaster_timeline ON disasters(settlement,began,kind);
CREATE TABLE hazard_surveys(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    sponsor INTEGER REFERENCES people(id), priority TEXT NOT NULL, score INTEGER NOT NULL CHECK(score>=0),
    PRIMARY KEY(settlement,year)
);
CREATE TABLE hazard_survey_findings(
    settlement INTEGER NOT NULL, year INTEGER NOT NULL, kind TEXT NOT NULL,
    episodes INTEGER NOT NULL CHECK(episodes>=0), peak INTEGER NOT NULL CHECK(peak>=0),
    damage INTEGER NOT NULL CHECK(damage>=0), prevented INTEGER NOT NULL CHECK(prevented>=0),
    exposure INTEGER NOT NULL CHECK(exposure>=0), score INTEGER NOT NULL CHECK(score>=0),
    PRIMARY KEY(settlement,year,kind),
    FOREIGN KEY(settlement,year) REFERENCES hazard_surveys(settlement,year)
);
"""


WINDOW = 12
INTERVAL = 4
HAZARDS = ('flood', 'drought', 'wildfire', 'cold snap')


@dataclass(frozen=True)
class Finding:
    """Finding data and behavior."""
    kind: str
    episodes: int
    peak: int
    damage: int
    prevented: int
    exposure: int
    score: int


def weather_exposure(terrain, rows):
    """Weather exposure.

    Parameters: terrain, rows.
    """
    exposure = dict.fromkeys(HAZARDS, 0)
    for moisture, temperature in rows:
        if terrain in ('river valley', 'wetland'):
            exposure['flood'] += max(0, moisture - 74) // 3
        if terrain == 'forest' and moisture < 44:
            exposure['wildfire'] += max(0, temperature - 62) // 3
        exposure['drought'] += max(0, 37 - moisture) // 3
        exposure['cold snap'] += max(0, 29 - temperature) // 3
    return exposure


def event_losses(db, sid, since, year):
    """Event losses.

    Parameters: db, sid, since, year.
    """
    return {kind: (episodes, peak, damage, weighted) for kind, episodes, peak, damage, weighted in db.execute('''
        WITH events AS (
            SELECT d.id,d.kind,d.began,d.intensity,coalesce(sum(c.damage),0) damage
            FROM disasters d LEFT JOIN climate_years c ON c.disaster=d.id
              AND c.settlement=d.settlement AND c.year<=?
            WHERE d.settlement=? AND d.began BETWEEN ? AND ?
            GROUP BY d.id
        )
        SELECT kind,count(*),max(intensity),sum(damage),
               sum((intensity+damage*8)*(began-?+1)/?)
        FROM events GROUP BY kind''', (year, sid, since, year, since, WINDOW))}


def mitigation(db, sid, since, year):
    """Mitigation.

    Parameters: db, sid, since, year.
    """
    return dict(db.execute('''SELECT d.kind,sum(a.prevented) FROM civil_defense_actions a
        JOIN civil_defenses f ON f.id=a.defense JOIN disasters d ON d.id=a.disaster
        WHERE f.settlement=? AND a.year BETWEEN ? AND ? GROUP BY d.kind''', (sid, since, year)))


def findings(db, sid, terrain, year):
    """Findings.

    Parameters: db, sid, terrain, year.
    """
    since = year - WINDOW + 1
    weather = db.execute('''SELECT
        moisture,
        temperature
    FROM climate_years WHERE settlement=?
        AND year BETWEEN ? AND ?''', (sid, since, year))
    exposure = weather_exposure(terrain, weather)
    losses = event_losses(db, sid, since, year)
    prevented = mitigation(db, sid, since, year)
    result = []
    for kind in HAZARDS:
        episodes, peak, damage, weighted = losses.get(kind, (0, 0, 0, 0))
        score = weighted + exposure[kind] * 2
        result.append(Finding(kind, episodes, peak, damage,
                      prevented.get(kind, 0), exposure[kind], score))
    return sorted(result, key=lambda item: (-item.score, -item.peak, item.kind))


def schedule(db, year):
    """Schedule.

    Parameters: db, year.
    """
    return db.execute('''SELECT
        s.id,
        s.terrain,
        c.leader
    FROM settlements s
        JOIN councils c ON c.settlement=s.id
        WHERE s.population>=100 AND c.leader IS NOT NULL AND (s.id+?)%?=0
          AND EXISTS (SELECT 1 FROM climate_years w WHERE w.settlement=s.id AND w.year<=?-2)
        ORDER BY s.id''', (year, INTERVAL, year)).fetchall()


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    for sid, terrain, sponsor in schedule(db, year):
        report = findings(db, sid, terrain, year)
        top = report[0]
        prior = db.execute('''SELECT priority FROM hazard_surveys WHERE settlement=?
            ORDER BY year DESC LIMIT 1''', (sid,)).fetchone()
        priority = top.kind if top.score else 'none'
        db.execute('INSERT INTO hazard_surveys VALUES(?,?,?,?,?)',
                   (sid, year, sponsor, priority, top.score))
        db.executemany('INSERT INTO hazard_survey_findings VALUES(?,?,?,?,?,?,?,?,?)',
                       ((sid, year, row.kind, row.episodes, row.peak, row.damage, row.prevented, row.exposure, row.score)
                        for row in report))
        if priority != 'none' and (prior is None or prior[0] != priority):
            record(db, year, 'hazard_priority_changed', sponsor,
                   f'Settlement #{sid} identified {priority} as its leading hazard with risk score {top.score}')


def priorities(db, sid, year):
    """Priorities.

    Parameters: db, sid, year.
    """
    return dict(db.execute('''SELECT
        kind,
        score
    FROM hazard_survey_findings WHERE settlement=?
        AND year=(SELECT max(year) FROM hazard_surveys WHERE settlement=? AND year BETWEEN ? AND ?)''',
                           (sid, sid, year - INTERVAL, year)))


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    reports = db.execute('''SELECT
        year,
        priority,
        score,
        sponsor
    FROM hazard_surveys WHERE settlement=?
        ORDER BY year DESC LIMIT 6''', (sid,)).fetchall()
    for year, priority, score, sponsor in reports:
        print(f'Year {year} | leading risk {priority} ({score}) | survey commissioned by #{sponsor}')
        for kind, episodes, peak, damage, prevented, exposure, risk in db.execute('''SELECT
            kind,
            episodes,
            peak,
            damage,
            prevented,
            exposure,
            score
        FROM hazard_survey_findings
            WHERE settlement=? AND year=? ORDER BY score DESC,kind''', (sid, year)):
            print(f'  {kind} | score {risk} | {episodes} events, peak {peak}, damage {damage}'
                  f' | extreme weather {exposure}, yield points protected {prevented}')
