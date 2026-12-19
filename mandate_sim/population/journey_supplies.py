"""Arrival provisions reserved from the receiving town's food stores."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE relocation_provisions(
    plan INTEGER PRIMARY KEY REFERENCES relocation_plans(id),
    packed INTEGER NOT NULL CHECK(packed>0),
    used INTEGER NOT NULL DEFAULT 0 CHECK(used>=0),
    released INTEGER NOT NULL DEFAULT 0 CHECK(released>=0),
    packed_year INTEGER NOT NULL, settled INTEGER,
    CHECK(used+released<=packed),
    CHECK(settled IS NULL OR used+released=packed)
);
CREATE TABLE relocation_provision_entries(
    plan INTEGER NOT NULL REFERENCES relocation_provisions(plan),
    year INTEGER NOT NULL, action TEXT NOT NULL CHECK(action IN ('packed','used','released')),
    quantity INTEGER NOT NULL CHECK(quantity>0), PRIMARY KEY(plan,year,action)
);
"""


def take(db, town, amount):
    """Take.

    Parameters: db, town, amount.
    """
    return db.execute('''UPDATE settlements SET food=food-?
        WHERE id=? AND shortage=0 AND food-?>=population/5''', (amount, town, amount)).rowcount == 1


def entry(db, plan, year, action, quantity):
    """Entry.

    Parameters: db, plan, year, action, quantity.
    """
    if quantity > 0:
        db.execute('''INSERT INTO relocation_provision_entries VALUES(?,?,?,?)
            ON CONFLICT(plan,year,action) DO UPDATE SET quantity=quantity+excluded.quantity''',
                   (plan, year, action, quantity))


def pack(db, year, plan, town, people):
    """Pack.

    Parameters: db, year, plan, town, people.
    """
    wanted = max(1, people * 2)
    current = db.execute('SELECT packed FROM relocation_provisions WHERE plan=? AND settled IS NULL',
                         (plan,)).fetchone()
    held = current[0] if current else 0
    amount = wanted - held
    if amount <= 0:
        return True
    if not take(db, town, amount):
        return False
    db.execute('''INSERT INTO relocation_provisions(plan,packed,packed_year) VALUES(?,?,?)
        ON CONFLICT(plan) DO UPDATE SET packed=packed+excluded.packed''', (plan, amount, year))
    entry(db, plan, year, 'packed', amount)
    return True


def settle(db, year, plan, town, arrivals):
    """Settle.

    Parameters: db, year, plan, town, arrivals.
    """
    current = db.execute('SELECT packed FROM relocation_provisions WHERE plan=? AND settled IS NULL',
                         (plan,)).fetchone()
    if current is None:
        return
    packed = current[0]
    used = min(packed, arrivals * 2)
    released = packed - used
    db.execute('UPDATE settlements SET food=food+? WHERE id=?', (released, town))
    db.execute('UPDATE relocation_provisions SET used=?,released=?,settled=? WHERE plan=?',
               (used, released, year, plan))
    entry(db, plan, year, 'used', used)
    entry(db, plan, year, 'released', released)
    if used:
        record(db, year, 'relocation_provisions_used', None,
               f'Settlement #{town} issued {used} food to arrivals from relocation plan #{plan}')


def inspect(db, plan):
    """Inspect.

    Parameters: db, plan.
    """
    for year, action, quantity in db.execute('''SELECT
        year,
        action,
        quantity
    FROM relocation_provision_entries
        WHERE plan=? ORDER BY year,CASE action WHEN 'packed' THEN 0 WHEN 'used' THEN 1 ELSE 2 END''', (plan,)):
        print(f'  Year {year} | {quantity} food {action}')
