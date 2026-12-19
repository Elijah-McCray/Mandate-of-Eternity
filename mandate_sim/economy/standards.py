"""Local craft standards, inspected lots and traceable input certification."""

from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import labor_capacity
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE craft_standards(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), product TEXT NOT NULL,
    revision INTEGER NOT NULL, previous INTEGER REFERENCES craft_standards(id),
    author INTEGER NOT NULL REFERENCES people(id), adopted INTEGER NOT NULL, retired INTEGER,
    unit TEXT NOT NULL, minimum INTEGER NOT NULL CHECK(minimum BETWEEN 1 AND 100),
    tolerance INTEGER NOT NULL CHECK(tolerance BETWEEN 0 AND 30), UNIQUE(settlement,product,revision)
);
CREATE UNIQUE INDEX active_craft_standard ON craft_standards(settlement,product) WHERE retired IS NULL;
CREATE TABLE lot_certifications(
    lot INTEGER NOT NULL REFERENCES service_lots(id), standard INTEGER NOT NULL REFERENCES craft_standards(id),
    inspector INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    estimate INTEGER NOT NULL CHECK(estimate BETWEEN 1 AND 100),
    uncertainty INTEGER NOT NULL CHECK(uncertainty BETWEEN 0 AND 30),
    accepted INTEGER NOT NULL CHECK(accepted IN (0,1)), PRIMARY KEY(lot,standard)
);
CREATE TABLE input_certifications(
    work INTEGER NOT NULL, line INTEGER NOT NULL, lot INTEGER NOT NULL, standard INTEGER NOT NULL,
    PRIMARY KEY(work,line), FOREIGN KEY(work,line) REFERENCES production_inputs(work,line),
    FOREIGN KEY(lot,standard) REFERENCES lot_certifications(lot,standard)
);
"""


def inspector(db, town, year):
    """Inspector.

    Parameters: db, town, year.
    """
    candidates = db.execute('''SELECT p.id,p.comprehension,coalesce(a.literacy,0) FROM people p
        JOIN professions f ON f.person=p.id LEFT JOIN academic_profiles a ON a.person=p.id
        WHERE p.home=? AND p.death IS NULL AND f.profession IN ('scribe','artisan') AND ?-p.birth>=21
          AND NOT EXISTS(SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY p.comprehension+coalesce(a.literacy,0) DESC,p.id''', (town, year)).fetchall()
    available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                             'quality inspection', 12)
    if not available:
        return None
    person = available[0]
    return next(row for row in candidates if row[0] == person)


def adopt(db, year):
    """Adopt.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT site,product,count(*) FROM service_lots WHERE created<? AND expires>?
        GROUP BY site,product HAVING count(*)>=3 ORDER BY site,product''', (year, year)).fetchall()
    for town, product, count in candidates:
        if db.execute('SELECT 1 FROM craft_standards WHERE settlement=? AND product=? AND retired IS NULL',
                      (town, product)).fetchone():
            continue
        person = inspector(db, town, year)
        if not person or not adjust(db, town, 'paper', -1):
            continue
        identity = db.execute('''INSERT INTO craft_standards(settlement,product,revision,author,adopted,unit,minimum,tolerance)
            VALUES(?,?,1,?,?,'unit',45,12)''', (town, product, person[0], year)).lastrowid
        labor_capacity.record_service(
            db, year, person[0], 'quality inspection', 'craft standard', identity)
        record(db, year, 'craft_standard_adopted',
               person[0], f'Standard #{identity} adopted for {product}')


def inspect_lots(db, year, seed):
    """Inspect lots.

    Parameters: db, year, seed.
    """
    rows = db.execute('''SELECT
        l.id,
        l.site,
        l.quality,
        s.id,
        s.minimum,
        s.tolerance
    FROM service_lots l
        JOIN craft_standards s ON s.settlement=l.site AND s.product=l.product AND s.retired IS NULL
        WHERE l.available>l.reserved AND l.expires>? AND l.created<=? AND NOT EXISTS(
            SELECT 1 FROM lot_certifications c WHERE c.lot=l.id AND c.standard=s.id)
        ORDER BY l.site,l.id''', (year, year)).fetchall()
    for lot, town, quality, standard, minimum, tolerance in rows:
        person = inspector(db, town, year)
        if not person:
            continue
        identity, mind, literacy = person
        uncertainty = max(1, min(30, 18 - (mind + literacy) // 12))
        estimate = max(1, min(100, quality + rng_for(seed, 'lot-inspection',
                       lot, standard).randint(-uncertainty, uncertainty)))
        accepted = int(estimate - uncertainty >= minimum - tolerance)
        db.execute('INSERT INTO lot_certifications VALUES(?,?,?,?,?,?,?)',
                   (lot, standard, identity, year, estimate, uncertainty, accepted))
        labor_capacity.record_service(
            db, year, identity, 'quality inspection', 'lot certification', lot)


def revise(db, year):
    """Revise.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT s.id,s.settlement,s.product,s.revision,s.minimum,s.tolerance,
        count(*),sum(c.accepted) FROM craft_standards s JOIN lot_certifications c ON c.standard=s.id
        WHERE s.retired IS NULL AND s.adopted<=? AND c.year>=?
        GROUP BY s.id HAVING count(*)>=4 AND sum(c.accepted)*2<count(*)
        ORDER BY s.settlement,s.product''', (year - 4, year - 5)).fetchall()
    for prior, town, product, revision, minimum, tolerance, observations, accepted in candidates:
        if revision >= 4 or (minimum <= 35 and tolerance >= 20):
            continue
        author = inspector(db, town, year)
        if not author or not adjust(db, town, 'paper', -2):
            continue
        next_min = max(35, minimum - 3)
        next_tolerance = min(20, tolerance + 2)
        db.execute('UPDATE craft_standards SET retired=? WHERE id=?', (year, prior))
        new = db.execute('''INSERT INTO craft_standards(settlement,product,revision,previous,author,adopted,
            unit,minimum,tolerance) VALUES(?,?,?,?,?,?,'unit',?,?)''',
                         (town, product, revision + 1, prior, author[0], year, next_min, next_tolerance)).lastrowid
        labor_capacity.record_service(
            db, year, author[0], 'quality inspection', 'craft standard', new)
        record(db, year, 'craft_standard_revised', author[0],
               f'Standard #{new} replaced #{prior} after {observations-accepted} rejected inspections')


def cite_input(db, work, line, lot):
    """Cite input.

    Parameters: db, work, line, lot.
    """
    db.execute('''INSERT INTO input_certifications SELECT ?,?,c.lot,c.standard FROM lot_certifications c
        JOIN craft_standards s ON s.id=c.standard WHERE c.lot=? AND c.accepted=1 AND s.retired IS NULL
        ORDER BY s.revision DESC LIMIT 1''', (work, line, lot))


def step(db, year, seed):
    """Step.

    Parameters: db, year, seed.
    """
    revise(db, year)
    adopt(db, year)
    inspect_lots(db, year, seed)


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, product, revision, minimum, tolerance, year in db.execute('''SELECT
        id,
        product,
        revision,
        minimum,
        tolerance,
        adopted
    FROM craft_standards WHERE settlement=? ORDER BY adopted DESC,id DESC LIMIT 15 OFFSET ?''',
                                                                            (town, (page - 1) * 15)):
        print(
            f'Standard #{identity} {product} v{revision} | {year} | minimum {minimum} ± {tolerance}')
        for lot, inspector_id, when, estimate, uncertainty, accepted in db.execute('''SELECT
            lot,
            inspector,
            year,
            estimate,
            uncertainty,
            accepted
        FROM lot_certifications WHERE standard=? ORDER BY year DESC,lot DESC LIMIT 5''',
                                                                                   (identity,)):
            print(f'  Lot #{lot} | inspector #{inspector_id} | {when} | {estimate} ± {uncertainty} | '
                  f'{"accepted" if accepted else "rejected"}')
