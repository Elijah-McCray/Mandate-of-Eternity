"""Developmental expression of innate roots and physiques."""
SCHEMA = """
CREATE TABLE gift_expression(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    expression INTEGER NOT NULL CHECK(expression BETWEEN 0 AND 100),
    stability INTEGER NOT NULL CHECK(stability BETWEEN 0 AND 100),
    reviewed INTEGER NOT NULL
);
CREATE TABLE gift_expression_years(
    person INTEGER NOT NULL REFERENCES gift_expression(person),
    year INTEGER NOT NULL,
    qi INTEGER NOT NULL CHECK(qi BETWEEN 0 AND 100),
    expression_before INTEGER NOT NULL,
    expression_after INTEGER NOT NULL,
    stability_before INTEGER NOT NULL,
    stability_after INTEGER NOT NULL,
    progress INTEGER NOT NULL CHECK(progress>=0),
    PRIMARY KEY(person,year)
);
"""


def step(db, year, preset):
    """Step.

    Parameters: db, year, preset.
    """
    rows = db.execute("""SELECT p.id,p.aptitude,p.bone,p.physique,p.root,s.qi,
        coalesce(g.expression,min(65,15+p.aptitude/4+p.physique*5)),
        coalesce(g.stability,min(85,35+p.bone*8)),coalesce(f.strain,0),
        EXISTS(SELECT 1 FROM technique_practice_years t WHERE t.person=p.id AND t.year=? AND t.applied=1)
        FROM people p JOIN settlements s ON s.id=p.home LEFT JOIN gift_expression g ON g.person=p.id
        JOIN ordinary_practice pr ON pr.person=p.id AND pr.year=? AND pr.outcome='practiced'
        LEFT JOIN cultivation_foundations f ON f.person=p.id
        WHERE p.death IS NULL AND p.realm<10 AND (p.root>0 OR p.physique>0) AND ?-p.birth>=14
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
        ORDER BY p.id""", (year, year, year)).fetchall()
    for person, aptitude, bone, physique, root, qi, expression, stability, strain, practiced in rows:
        if preset == 'dawn' and not practiced:
            continue
        gain = max(0, 1 + qi // 30 + bone + physique - strain // 35)
        after = min(100, expression + gain)
        steady = max(0, min(100, stability + int(qi >= 45) - int(strain >= 60)))
        bonus = min(3, max(0, (after - 40) // 20)) * int(steady >= 35)
        db.execute("""INSERT INTO gift_expression VALUES(?,?,?,?) ON CONFLICT(person) DO UPDATE SET
            expression=excluded.expression,stability=excluded.stability,reviewed=excluded.reviewed""",
                   (person, after, steady, year))
        db.execute("INSERT INTO gift_expression_years VALUES(?,?,?,?,?,?,?,?)",
                   (person, year, qi, expression, after, stability, steady, bonus))
        if bonus:
            db.execute("UPDATE people SET progress=progress+? WHERE id=?", (bonus, person))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        year,
        qi,
        expression_before,
        expression_after,
        stability_before,
        stability_after,
        progress
    FROM gift_expression_years WHERE person=? ORDER BY year DESC LIMIT 16 OFFSET ?""",
                      (person, (page - 1) * 15)).fetchall()
    for year, qi, before, after, old, new, progress in rows[:15]:
        print(f'{year} | qi {qi} | expression {before}->{after} | stability {old}->{new} | progress +{progress}')
    if len(rows) > 15:
        print(f'More records on page {page+1}.')
