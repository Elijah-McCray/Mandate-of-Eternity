"""Scheduled preventive repairs for ordinary civic buildings."""

from mandate_sim.economy import facility_history, material_holds
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.world.rules import get

SCHEMA = """
CREATE TABLE civic_repair_work(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), facility INTEGER NOT NULL REFERENCES civic_facilities(id),
    tools INTEGER NOT NULL CHECK(tools>0), funds INTEGER NOT NULL CHECK(funds>0),
    tools_used INTEGER NOT NULL DEFAULT 0 CHECK(tools_used BETWEEN 0 AND tools),
    paid INTEGER NOT NULL DEFAULT 0 CHECK(paid BETWEEN 0 AND funds),
    closed INTEGER, outcome TEXT
);
CREATE UNIQUE INDEX active_civic_repair ON civic_repair_work(facility) WHERE closed IS NULL;
"""


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    if not get(db, 'scheduled-civic-repairs'):
        return
    rows = db.execute("""SELECT
        f.id,
        f.settlement,
        f.condition
    FROM civic_facilities f
        JOIN settlements s ON s.id=f.settlement WHERE f.closed IS NULL AND f.opened<?
          AND f.building IN ('Civic Hall','Trade School','Waystation','Granary','Dispensary')
          AND f.condition BETWEEN 35 AND 81 AND s.shortage=0
          AND NOT EXISTS(SELECT 1 FROM civic_repair_work r WHERE r.facility=f.id AND r.closed IS NULL)
        ORDER BY f.condition,f.id""", (year,)).fetchall()
    for facility, town, condition in rows:
        artisan = db.execute("""SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND f.profession='artisan' AND ?-p.birth>=21
              AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id AND w.status='active')
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 1""", (town, year)).fetchone()
        if not artisan or tasks.obstacle(db, artisan[0], town):
            continue
        db.execute('SAVEPOINT civic_repair_plan')
        try:
            if not db.execute("""UPDATE settlement_economy SET treasury=treasury-12
                WHERE settlement=? AND tools>=4 AND treasury>=24""", (town,)).rowcount:
                raise tasks.Unavailable('Repair supplies unavailable')
            work = tasks.start(db, actor=artisan[0], site=town, activity='repair civic building', slot='public workshop',
                               now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR // 3,
                               context={'facility': facility}, motive='prevent civic infrastructure failure')
            if not work:
                raise tasks.Unavailable('Repair artisan unavailable')
            if not material_holds.reserve_municipal(db, work, 'tools', 4):
                raise tasks.Unavailable('Repair tools unavailable')
            db.execute(
                'INSERT INTO civic_repair_work(work,facility,tools,funds) VALUES(?,?,4,12)', (work, facility))
        except tasks.Unavailable:
            db.execute('ROLLBACK TO civic_repair_plan')
        finally:
            db.execute('RELEASE civic_repair_plan')


def settle(db, order, tick, success):
    """Settle.

    Parameters: db, order, tick, success.
    """
    row = db.execute("""SELECT
        facility,
        tools,
        funds
    FROM civic_repair_work WHERE work=? AND closed IS NULL""",
                     (order.id,)).fetchone()
    if not row:
        return
    facility, tools, funds = row
    elapsed = max(0, min(order.due - order.started, tick - order.started))
    duration = order.due - order.started
    used = tools if success else (tools * elapsed + duration - 1) // duration
    paid = funds if success else (funds * elapsed + duration - 1) // duration
    tracked = db.execute('SELECT 1 FROM work_municipal_holds WHERE work=?', (order.id,)).fetchone()
    if tracked:
        percent = 100 if success else (100 * elapsed + duration - 1) // duration
        material_holds.settle_municipal(db, order.id, tick, percent)
        used = db.execute('SELECT coalesce(sum(consumed),0) FROM work_municipal_holds WHERE work=?',
                          (order.id,)).fetchone()[0]
    db.execute('UPDATE settlement_economy SET tools=tools+?,treasury=treasury+? WHERE settlement=?',
               (0 if tracked else tools - used, funds - paid, order.site))
    if paid:
        db.execute("""INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person)
            DO UPDATE SET amount=personal_savings.amount+excluded.amount""", (order.actor, paid))
    db.execute('UPDATE civic_repair_work SET tools_used=?,paid=?,closed=?,outcome=? WHERE work=?',
               (used, paid, tick // scheduler.DAYS_PER_YEAR, 'repaired' if success else 'interrupted', order.id))


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    row = db.execute("""SELECT
        f.id,
        f.condition,
        f.closed
    FROM civic_repair_work r
        JOIN civic_facilities f ON f.id=r.facility WHERE r.work=? AND r.closed IS NULL""", (order.id,)).fetchone()
    if not row or row[2] is not None:
        return tasks.Outcome('Facility unavailable', 'interrupted', 0)
    facility, condition, _ = row
    after = min(100, condition + 12)
    facility_history.change(db, facility, order.due // scheduler.DAYS_PER_YEAR, after, 'scheduled preventive repair',
                            tick=order.due)
    settle(db, order, order.due, True)
    return tasks.Outcome(f'Civic building condition {condition} to {after}')


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for work, facility, tools, paid, closed, outcome in db.execute("""SELECT
        r.work,
        r.facility,
        r.tools_used,
        r.paid,
        r.closed,
        r.outcome
    FROM civic_repair_work r JOIN work_orders w ON w.id=r.work
        WHERE w.site=? ORDER BY r.work DESC LIMIT 15 OFFSET ?""", (town, (page - 1) * 15)):
        print(
            f'Work #{work} | facility #{facility} | tools used {tools} | paid {paid} | {outcome or "active"}')
