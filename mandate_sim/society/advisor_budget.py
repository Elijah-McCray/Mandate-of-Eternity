"""Persistent annual request budgets for the optional decision provider."""

from mandate_sim.world.rules import get

SCHEMA = """
CREATE TABLE advisor_requests(
    fingerprint TEXT PRIMARY KEY, actor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, ordinal INTEGER NOT NULL CHECK(ordinal>0),
    outcome TEXT NOT NULL CHECK(outcome IN ('reserved','accepted','unavailable')),
    UNIQUE(year,ordinal)
);
"""


def reserve(db, fingerprint, actor, year):
    """Reserve.

    Parameters: db, fingerprint, actor, year.
    """
    prior = db.execute('SELECT outcome FROM advisor_requests WHERE fingerprint=?',
                       (fingerprint,)).fetchone()
    if prior:
        return False
    limit = get(db, 'advisor-year-budget')
    count = db.execute('SELECT count(*) FROM advisor_requests WHERE year=?', (year,)).fetchone()[0]
    if count >= limit:
        return False
    db.execute("INSERT INTO advisor_requests VALUES(?,?,?,?,'reserved')",
               (fingerprint, actor, year, count + 1))
    return True


def finish(db, fingerprint, accepted):
    """Finish.

    Parameters: db, fingerprint, accepted.
    """
    db.execute("UPDATE advisor_requests SET outcome=? WHERE fingerprint=? AND outcome='reserved'",
               ('accepted' if accepted else 'unavailable', fingerprint))


def inspect(db):
    """Inspect.

    Parameters: db.
    """
    print(f'Annual advisor request limit: {get(db,"advisor-year-budget")}')
    for year, count, accepted in db.execute("""SELECT year,count(*),sum(outcome='accepted')
        FROM advisor_requests GROUP BY year ORDER BY year DESC LIMIT 20"""):
        print(f'{year} | {count} requests | {accepted} accepted')
