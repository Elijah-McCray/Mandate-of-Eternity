"""Road councils use recorded closures and spoilage to prioritize freight routes."""


SCHEMA = """
CREATE TABLE freight_road_priorities(
    project INTEGER PRIMARY KEY REFERENCES road_projects(id),
    blocked_years INTEGER NOT NULL CHECK(blocked_years>=0),
    delays INTEGER NOT NULL CHECK(delays>=0),
    spoiled INTEGER NOT NULL CHECK(spoiled>=0),
    score INTEGER NOT NULL CHECK(score>0)
);
CREATE INDEX grain_delay_timeline ON grain_contract_delays(year,contract);
"""


def disruptions(db, year):
    """Disruptions.

    Parameters: db, year.
    """
    return {(first, second): (blocked, delays, spoiled) for first, second, blocked, delays, spoiled in db.execute('''
        WITH closures AS (
            SELECT first,second,sum(blocked) AS blocked FROM road_conditions
            WHERE year BETWEEN ?-4 AND ? GROUP BY first,second HAVING sum(blocked)>0
        ), freight AS (
            SELECT min(c.buyer,c.seller) first,max(c.buyer,c.seller) second,
                count(*) AS delays,sum(d.spoiled) AS spoiled
            FROM grain_contract_delays d JOIN grain_contracts c ON c.id=d.contract
            WHERE d.year BETWEEN ?-4 AND ? AND d.reason IN ('road closed','route gone')
            GROUP BY min(c.buyer,c.seller),max(c.buyer,c.seller)
        ), links AS (
            SELECT first,second FROM closures UNION SELECT first,second FROM freight
        )
        SELECT l.first,l.second,coalesce(c.blocked,0),coalesce(f.delays,0),coalesce(f.spoiled,0)
        FROM links l LEFT JOIN closures c USING(first,second) LEFT JOIN freight f USING(first,second)
    ''', (year, year, year, year))}


def score(incident):
    """Score.

    Parameters: incident.
    """
    blocked, delays, spoiled = incident
    return blocked * 7 + delays * 10 + min(20, spoiled)


def proposal(surface, crossing, condition, trust, incident):
    """Proposal.

    Parameters: surface, crossing, condition, trust, incident.
    """
    blocked, delays, _ = incident
    if trust < 55 or score(incident) < 20:
        return None
    if crossing == 'ford' and trust >= 62 and (blocked >= 2 or delays >= 2):
        return 'bridge', 26, 16, 3
    if condition < 78:
        return 'repair', 13, 8, 1
    if surface == 'trail':
        return 'graded', 20, 12, 2
    return None


def record_project(db, project, incident):
    """Record project.

    Parameters: db, project, incident.
    """
    db.execute('INSERT INTO freight_road_priorities VALUES(?,?,?,?,?)',
               (project, *incident, score(incident)))


def inspect(db, town):
    """Inspect.

    Parameters: db, town.
    """
    for first, second, program, year, blocked, delays, spoiled in db.execute('''SELECT
        p.first,
        p.second,
        p.program,
        p.started,
        f.blocked_years,
        f.delays,
        f.spoiled
    FROM freight_road_priorities f JOIN road_projects p ON p.id=f.project
        WHERE p.first=? OR p.second=? ORDER BY p.started DESC,p.id DESC LIMIT 12''', (town, town)):
        peer = second if first == town else first
        print(f'  Year {year} | {program} toward #{peer} | {blocked} closure years, {delays} freight delays'
              f', {spoiled} grain spoiled')
