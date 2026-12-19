"""Reconstruct lost ordinary craft designs from accessible surviving objects."""

import json

from mandate_sim.economy import ordinary_goods, production, material_holds
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE craft_reconstructions(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), parent INTEGER NOT NULL REFERENCES process_designs(id),
    first_object INTEGER NOT NULL REFERENCES ordinary_objects(id),
    second_object INTEGER NOT NULL REFERENCES ordinary_objects(id),
    result_design INTEGER REFERENCES process_designs(id), closed INTEGER, outcome TEXT,
    CHECK(first_object<>second_object)
);
CREATE UNIQUE INDEX active_craft_reconstruction ON craft_reconstructions(parent) WHERE closed IS NULL;
"""


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    candidates = db.execute("""SELECT d.id,d.process,d.revision,f.settlement,min(o.id),max(o.id)
        FROM process_designs d JOIN service_lots l ON l.origin IN (
            SELECT work FROM production_orders WHERE design=d.id AND outcome='delivered')
        JOIN ordinary_objects o ON o.lot=l.id JOIN schools f ON f.id=o.school
        WHERE d.revision>1 AND d.revision<6 AND o.retired IS NULL AND o.condition>=40 AND f.closed IS NULL
          AND NOT EXISTS(SELECT 1 FROM process_designs n WHERE n.parent=d.id)
          AND NOT EXISTS(SELECT 1 FROM craft_reconstructions r WHERE r.parent=d.id AND r.closed IS NULL)
          AND NOT EXISTS(SELECT 1 FROM process_access a JOIN people p ON p.id=a.person
              WHERE a.design=d.id AND p.death IS NULL)
        GROUP BY d.id,f.settlement HAVING count(DISTINCT o.id)>=2 ORDER BY d.id,f.settlement""").fetchall()
    for parent, product, revision, town, first, second in candidates:
        if product not in ordinary_goods.CATALOG:
            continue
        if db.execute('SELECT 1 FROM craft_reconstructions WHERE parent=? AND closed IS NULL',
                      (parent,)).fetchone():
            continue
        researcher = db.execute("""SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND f.profession='artisan' AND ?-p.birth>=21
              AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id AND w.status='active')
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 1""", (town, year)).fetchone()
        if not researcher or tasks.obstacle(db, researcher[0], town):
            continue
        db.execute('SAVEPOINT reconstruction_plan')
        try:
            work = tasks.start(db, actor=researcher[0], site=town, activity='reconstruct craft', slot='instruction',
                               now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR,
                               context={'parent': parent, 'first': first, 'second': second},
                               motive='compare surviving ordinary objects')
            if not work or not material_holds.reserve(db, work, 'paper', 1):
                raise tasks.Unavailable('Researcher or paper unavailable')
            db.execute('INSERT INTO craft_reconstructions(work,parent,first_object,second_object) VALUES(?,?,?,?)',
                       (work, parent, first, second))
        except tasks.Unavailable:
            db.execute('ROLLBACK TO reconstruction_plan')
        finally:
            db.execute('RELEASE reconstruction_plan')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        r.parent,
        r.first_object,
        r.second_object,
        d.process,
        d.revision,
        p.comprehension
    FROM craft_reconstructions r JOIN process_designs d ON d.id=r.parent
        JOIN people p ON p.id=? WHERE r.work=? AND r.closed IS NULL""", (order.actor, order.id)).fetchone()
    if not row:
        return tasks.Outcome('Reconstruction unavailable', 'interrupted', 0)
    parent, first, second, product, revision, mind = row
    objects = db.execute("""SELECT
        o.id,
        o.condition
    FROM ordinary_objects o JOIN service_lots l ON l.id=o.lot
        JOIN production_orders w ON w.work=l.origin JOIN schools s ON s.id=o.school
        WHERE o.id IN (?,?) AND w.design=? AND o.retired IS NULL AND s.closed IS NULL
          AND s.settlement=? AND o.condition>=40""", (first, second, parent, order.site)).fetchall()
    if len(objects) != 2 or db.execute('SELECT 1 FROM process_designs WHERE parent=?', (parent,)).fetchone():
        return tasks.Outcome('Evidence unavailable or design already revised', 'interrupted', 0)
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    chance = min(90, 15 + mind // 2 + min(condition for _, condition in objects) // 4)
    roll = rng_for(seed, 'craft reconstruction', order.id, order.actor).randrange(100)
    if roll >= chance:
        db.execute("UPDATE craft_reconstructions SET closed=?,outcome='inconclusive' WHERE work=?",
                   (year, order.id))
        return tasks.Outcome(f'Inconclusive reconstruction, roll {roll}/{chance}', 'failed')
    recipe = production.CATALOG[product]
    bill = json.dumps(recipe.inputs)
    design = db.execute("""INSERT INTO process_designs(process,revision,parent,designer,year,ingredients,
        difficulty,stability,lifespan,equipment) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        (product, revision + 1, parent, order.actor, year, bill, recipe.difficulty + 5, 55, recipe.lifetime, recipe.equipment)).lastrowid
    db.execute("INSERT INTO process_access VALUES(?,?,?,NULL,'reconstruction')",
               (order.actor, design, year))
    db.execute("""UPDATE craft_reconstructions SET result_design=?,closed=?,outcome='reconstructed' WHERE work=?""",
               (design, year, order.id))
    record(db, year, 'craft_reconstructed', order.actor,
           f'Reconstructed design #{design} from surviving objects #{first} and #{second}')
    return tasks.Outcome(f'Reconstructed approximate design #{design}')


def close(db, order, year, status):
    """Close.

    Parameters: db, order, year, status.
    """
    db.execute('UPDATE craft_reconstructions SET closed=?,outcome=? WHERE work=? AND closed IS NULL',
               (year, status, order.id))


def inspect(db, design, page=1):
    """Inspect.

    Parameters: db, design, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for work, first, second, result, outcome in db.execute("""SELECT
        work,
        first_object,
        second_object,
        result_design,
        outcome
    FROM craft_reconstructions WHERE parent=? OR result_design=? ORDER BY work DESC LIMIT 15 OFFSET ?""",
                                                           (design, design, (page - 1) * 15)):
        print(
            f'Work #{work} | objects #{first}, #{second} | design {result or "-"} | {outcome or "active"}')
