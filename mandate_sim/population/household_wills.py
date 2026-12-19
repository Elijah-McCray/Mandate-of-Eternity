"""Dated household wills with separate cash and durable object settlement."""

from mandate_sim.economy import material_holds
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record
from mandate_sim.world import provenance


SCHEMA = """
CREATE TABLE household_will_work(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), household INTEGER NOT NULL REFERENCES households(id),
    beneficiary INTEGER NOT NULL REFERENCES people(id), object INTEGER REFERENCES ordinary_objects(id),
    closed_tick INTEGER, result TEXT, CHECK((closed_tick IS NULL)=(result IS NULL))
);
CREATE UNIQUE INDEX open_household_will_work ON household_will_work(household) WHERE closed_tick IS NULL;
CREATE TABLE household_wills(
    id INTEGER PRIMARY KEY, work INTEGER NOT NULL UNIQUE REFERENCES household_will_work(work),
    household INTEGER NOT NULL REFERENCES households(id), steward INTEGER NOT NULL REFERENCES people(id),
    beneficiary INTEGER NOT NULL REFERENCES people(id), object INTEGER REFERENCES ordinary_objects(id),
    year INTEGER NOT NULL, retired INTEGER, issue_event INTEGER NOT NULL REFERENCES events(id),
    cash_event INTEGER REFERENCES events(id), object_event INTEGER REFERENCES events(id)
);
CREATE UNIQUE INDEX active_household_will ON household_wills(household) WHERE retired IS NULL;
CREATE INDEX household_will_history ON household_wills(household,id DESC);
"""


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    households = db.execute("""SELECT
        h.id,
        h.home,
        h.steward,
        h.founder,
        h.partner
    FROM households h JOIN people p ON p.id=h.steward
        WHERE h.dissolved IS NULL AND p.death IS NULL AND ?-p.birth>=55 AND h.savings>=18
          AND (h.id+?)%5=0 AND NOT EXISTS(SELECT 1 FROM household_will_work w
              WHERE w.household=h.id AND w.closed_tick IS NULL)
          AND NOT EXISTS(SELECT 1 FROM household_wills w JOIN people b ON b.id=w.beneficiary
              WHERE w.household=h.id AND w.retired IS NULL AND w.steward=h.steward AND b.death IS NULL)
        ORDER BY h.id""", (year, year)).fetchall()
    for household, site, steward, founder, partner in households:
        heir = db.execute("""SELECT p.id FROM people p JOIN household_members m ON m.person=p.id
            JOIN households h ON h.id=m.household WHERE m.departed IS NULL AND h.dissolved IS NULL
            AND h.id<>? AND p.death IS NULL AND ?-p.birth>=18
            AND (p.mother IN (?,?) OR p.father IN (?,?))
            ORDER BY p.home=? DESC,p.birth,p.id LIMIT 1""",
                          (household, year, founder, partner, founder, partner, site)).fetchone()
        if not heir:
            continue
        beneficiary = heir[0]
        obj = db.execute("""SELECT id FROM ordinary_objects WHERE household=? AND retired IS NULL
            ORDER BY price DESC,condition DESC,id LIMIT 1""", (household,)).fetchone()
        db.execute('SAVEPOINT draft_household_will')
        try:
            work = tasks.start(db, actor=steward, site=site, activity='record household will', slot='household',
                               now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR // 8,
                               context={'household': household, 'beneficiary': beneficiary}, motive='document estate wishes')
            if not work or not material_holds.reserve(db, work, 'paper', 1):
                raise tasks.Unavailable('Steward or writing material unavailable')
            db.execute('INSERT INTO household_will_work(work,household,beneficiary,object) VALUES(?,?,?,?)',
                       (work, household, beneficiary, obj[0] if obj else None))
        except tasks.Unavailable:
            db.execute('ROLLBACK TO draft_household_will')
        finally:
            db.execute('RELEASE draft_household_will')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        w.household,
        w.beneficiary,
        w.object
    FROM household_will_work w
        JOIN households h ON h.id=w.household JOIN people p ON p.id=w.beneficiary
        WHERE w.work=? AND w.closed_tick IS NULL AND h.dissolved IS NULL AND h.steward=?
          AND h.home=? AND p.death IS NULL""", (order.id, order.actor, order.site)).fetchone()
    if row is None:
        return tasks.Outcome('Stewardship or beneficiary changed', 'interrupted', 0)
    household, beneficiary, obj = row
    if obj is not None and not db.execute('''SELECT 1 FROM ordinary_objects
        WHERE id=? AND household=? AND retired IS NULL''', (obj, household)).fetchone():
        obj = None
    db.execute('UPDATE household_wills SET retired=? WHERE household=? AND retired IS NULL', (year, household))
    cause = record(db, year, 'household_will_recorded', order.actor,
                   f'Household #{household} named person #{beneficiary} for an estate share' +
                   (f' and object #{obj}' if obj is not None else ''))
    db.execute("""INSERT INTO household_wills(work,household,steward,beneficiary,object,year,issue_event)
        VALUES(?,?,?,?,?,?,?)""", (order.id, household, order.actor, beneficiary, obj, year, cause))
    return tasks.Outcome(f'Will recorded for household #{household}')


def close(db, work, tick, status):
    """Close.

    Parameters: db, work, tick, status.
    """
    material_holds.settle(db, work, tick, consume=status == 'completed')
    db.execute('UPDATE household_will_work SET closed_tick=?,result=? WHERE work=? AND closed_tick IS NULL',
               (tick, status, work))


def pay(db, household, person, year, amount):
    """Pay.

    Parameters: db, household, person, year, amount.
    """
    if amount <= 0:
        return
    db.execute("""INSERT INTO household_estates VALUES(?,?,?,?)
        ON CONFLICT(household,recipient) DO UPDATE SET amount=amount+excluded.amount""",
               (household, person, year, amount))
    db.execute("""INSERT INTO personal_savings VALUES(?,?)
        ON CONFLICT(person) DO UPDATE SET amount=amount+excluded.amount""", (person, amount))


def cash_share(db, household, year, savings):
    """Cash share.

    Parameters: db, household, year, savings.
    """
    row = db.execute("""SELECT
        w.id,
        w.beneficiary,
        w.issue_event
    FROM household_wills w
        JOIN people p ON p.id=w.beneficiary WHERE w.household=? AND w.retired IS NULL
        AND w.cash_event IS NULL AND p.death IS NULL""", (household,)).fetchone()
    amount = savings // 4
    if row is None or not amount:
        return savings
    will, beneficiary, cause = row
    pay(db, household, beneficiary, year, amount)
    event = provenance.record_after(db, year, 'household_will_cash_settled', beneficiary,
                                    f'Will #{will} transferred {amount} coins', ((cause, 'documented bequest'),))
    db.execute('UPDATE household_wills SET cash_event=? WHERE id=?', (event, will))
    return savings - amount


def object_recipient(db, household, obj):
    """Object recipient.

    Parameters: db, household, obj.
    """
    return db.execute("""SELECT
        w.id,
        h.id,
        h.home,
        w.issue_event
    FROM household_wills w
        JOIN people p ON p.id=w.beneficiary JOIN household_members m ON m.person=p.id AND m.departed IS NULL
        JOIN households h ON h.id=m.household WHERE w.household=? AND w.object=? AND w.retired IS NULL
          AND w.object_event IS NULL AND p.death IS NULL AND h.dissolved IS NULL AND h.id<>?""",
                      (household, obj, household)).fetchone()


def inspect(db, household, page=1):
    """Inspect.

    Parameters: db, household, page.
    """
    for identity, steward, beneficiary, obj, year, retired, issue, cash, transfer in page_rows(db, """
        SELECT id,steward,beneficiary,object,year,retired,issue_event,cash_event,object_event
        FROM household_wills WHERE household=? ORDER BY id DESC
    """, (household,), page):
        print(f'Will #{identity} | {year} | steward #{steward} | beneficiary #{beneficiary} | object {obj or "-"} '
              f'| superseded {retired if retired is not None else "-"}')
        print(
            f'  Record event #{issue} | cash event {cash or "-"} | custody event {transfer or "-"}')
