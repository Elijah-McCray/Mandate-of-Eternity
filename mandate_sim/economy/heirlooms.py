"""Durable household objects, upkeep and family inheritance."""
from mandate_sim.economy.workshops import adjust

SCHEMA = """
CREATE TABLE household_heirlooms(
    id INTEGER PRIMARY KEY, household INTEGER REFERENCES households(id),
    site INTEGER NOT NULL REFERENCES settlements(id), maker INTEGER NOT NULL REFERENCES people(id),
    material TEXT NOT NULL, created INTEGER NOT NULL, condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    retired INTEGER
);
CREATE TABLE heirloom_history(
    id INTEGER PRIMARY KEY, object INTEGER NOT NULL REFERENCES household_heirlooms(id),
    year INTEGER NOT NULL, action TEXT NOT NULL, household INTEGER REFERENCES households(id),
    condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100), UNIQUE(object,year,action)
);
CREATE INDEX heirlooms_by_household ON household_heirlooms(household,retired);
"""


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    objects = db.execute("""SELECT
        o.id,
        o.household,
        o.site,
        o.condition,
        h.home,
        h.dissolved
    FROM household_heirlooms o LEFT JOIN households h ON h.id=o.household
        WHERE o.retired IS NULL AND o.household IS NOT NULL ORDER BY o.id""").fetchall()
    for identity, household, site, condition, home, dissolved in objects:
        if dissolved is not None:
            heir = db.execute("""SELECT
                m.household,
                h.home
            FROM household_members m JOIN households h ON h.id=m.household
                JOIN people p ON p.id=m.person JOIN households old ON old.id=?
                WHERE m.departed IS NULL AND h.dissolved IS NULL
                  AND (p.mother IN (old.founder,old.partner) OR p.father IN (old.founder,old.partner))
                ORDER BY p.birth,p.id LIMIT 1""", (household,)).fetchone()
            owner, location = heir if heir else (None, site)
            db.execute('UPDATE household_heirlooms SET household=?,site=? WHERE id=?',
                       (owner, location, identity))
            db.execute('INSERT INTO heirloom_history(object,year,action,household,condition) VALUES(?,?,?,?,?)',
                       (identity, year, 'inherited' if heir else 'community custody', owner, condition))
            continue
        after = max(0, condition - 1 - int((identity + year) % 3 == 0))
        repaired = False
        if after < 65 and adjust(db, home, 'fittings', -1):
            after = min(100, after + 18)
            repaired = True
        db.execute('UPDATE household_heirlooms SET condition=?,site=?,retired=? WHERE id=?',
                   (after, home, year if after == 0 else None, identity))
        db.execute('INSERT INTO heirloom_history(object,year,action,household,condition) VALUES(?,?,?,?,?)',
                   (identity, year, 'retired' if not after else 'repaired' if repaired else 'worn', household, after))
    buyers = db.execute("""SELECT
        h.id,
        h.home,
        h.savings
    FROM households h JOIN settlements s ON s.id=h.home
        WHERE h.dissolved IS NULL AND h.savings>=30 AND s.shortage=0 AND (h.id+?)%23=0
          AND NOT EXISTS(SELECT 1 FROM household_heirlooms o WHERE o.household=h.id AND o.retired IS NULL)
        ORDER BY h.id""", (year,)).fetchall()
    for household, site, savings in buyers:
        maker = db.execute("""SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND f.profession='artisan'
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 1""", (site,)).fetchone()
        if not maker or not adjust(db, site, 'ceramics', -2):
            continue
        db.execute('UPDATE households SET savings=savings-12 WHERE id=?', (household,))
        db.execute('UPDATE settlement_economy SET treasury=treasury+12 WHERE settlement=?', (site,))
        identity = db.execute("""INSERT INTO household_heirlooms(household,site,maker,material,created,condition)
            VALUES(?,?,?,'ceramics',?,90)""", (household, site, maker[0], year)).lastrowid
        db.execute('INSERT INTO heirloom_history(object,year,action,household,condition) VALUES(?,?,?,?,?)',
                   (identity, year, 'commissioned', household, 90))


def inspect(db, household, page=1):
    """Inspect.

    Parameters: db, household, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        o.id,
        o.maker,
        o.material,
        h.year,
        h.action,
        h.condition
    FROM heirloom_history h
        JOIN household_heirlooms o ON o.id=h.object WHERE h.household=?
        ORDER BY h.year DESC,h.id DESC LIMIT 16 OFFSET ?""", (household, (page - 1) * 15)).fetchall()
    for identity, maker, material, year, action, condition in rows[:15]:
        print(f'{year} | object #{identity} {material} by #{maker} | {action} | condition {condition}')
    if len(rows) > 15:
        print(f'More records on page {page+1}.')
