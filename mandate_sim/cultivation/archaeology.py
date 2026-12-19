"""Scholarly interpretations of documented excavation layers."""
from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import labor_capacity

SCHEMA = """
CREATE TABLE archaeological_studies(
    id INTEGER PRIMARY KEY, ruin INTEGER NOT NULL, depth INTEGER NOT NULL,
    scholar INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    UNIQUE(ruin,depth), FOREIGN KEY(ruin,depth) REFERENCES excavation_layers(ruin,depth)
);
CREATE TABLE archaeological_consultations(
    expedition INTEGER PRIMARY KEY REFERENCES expeditions(id),
    study INTEGER NOT NULL REFERENCES archaeological_studies(id),
    year INTEGER NOT NULL, benefit INTEGER NOT NULL CHECK(benefit BETWEEN 1 AND 6)
);
"""


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    sources = db.execute("""SELECT
        l.ruin,
        l.depth,
        l.preservation,
        r.settlement
    FROM excavation_layers l
        JOIN ruins r ON r.id=l.ruin WHERE l.excavated IS NOT NULL AND l.excavated<?
          AND NOT EXISTS(SELECT 1 FROM archaeological_studies s WHERE s.ruin=l.ruin AND s.depth=l.depth)
        ORDER BY l.excavated,l.ruin,l.depth""", (year,)).fetchall()
    used = set()
    for ruin, depth, preservation, site in sources:
        if site in used:
            continue
        scholars = db.execute("""SELECT p.id,p.comprehension,coalesce(a.literacy,0) FROM people p
            JOIN professions f ON f.person=p.id AND f.profession='scribe'
            LEFT JOIN academic_profiles a ON a.person=p.id WHERE p.home=? AND p.death IS NULL
              AND p.comprehension+coalesce(a.literacy,0)>=110
              AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY p.comprehension+coalesce(a.literacy,0) DESC,p.id""", (site,)).fetchall()
        available = labor_capacity.service_slots(db, year, [row[0] for row in scholars],
                                                 'archaeological interpretation', 4)
        if not available or not adjust(db, site, 'paper', -1):
            continue
        person = available[0]
        _, mind, literacy = next(row for row in scholars if row[0] == person)
        confidence = min(100, max(1, (preservation + mind + literacy) // 3))
        study = db.execute('''INSERT INTO archaeological_studies(ruin,depth,scholar,year,confidence)
            VALUES(?,?,?,?,?)''', (ruin, depth, person, year, confidence)).lastrowid
        labor_capacity.record_service(db, year, person, 'archaeological interpretation',
                                      'archaeological study', study)
        used.add(site)


def consult(db, year, expedition, ruin, team):
    """Consult.

    Parameters: db, year, expedition, ruin, team.
    """
    people = [member[0] for member in team]
    if not people:
        return 0
    row = db.execute(f"""SELECT id,confidence FROM archaeological_studies WHERE ruin=? AND year<=?
        AND scholar IN ({','.join('?' for _ in people)}) ORDER BY confidence DESC,id LIMIT 1""",
                     (ruin, year, *people)).fetchone()
    if not row:
        return 0
    identity, confidence = row
    benefit = max(1, min(6, confidence // 15))
    db.execute('INSERT OR IGNORE INTO archaeological_consultations VALUES(?,?,?,?)',
               (expedition, identity, year, benefit))
    return benefit


def inspect(db, ruin):
    """Inspect.

    Parameters: db, ruin.
    """
    for depth, scholar, year, confidence in db.execute("""SELECT
        depth,
        scholar,
        year,
        confidence
    FROM archaeological_studies WHERE ruin=? ORDER BY depth""", (ruin,)):
        print(f'Layer {depth} | study by #{scholar} in {year} | confidence {confidence}')
