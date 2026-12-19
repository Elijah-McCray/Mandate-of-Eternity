"""Recorded separations and remarriage eligibility after bereavement."""

from mandate_sim.world.civilization import record
from mandate_sim.population.households import settle_household


SCHEMA = """
CREATE TABLE partnership_transitions(
    household INTEGER PRIMARY KEY REFERENCES households(id), year INTEGER NOT NULL,
    reason TEXT NOT NULL CHECK(reason IN ('bereavement','separation')),
    first INTEGER REFERENCES people(id), second INTEGER REFERENCES people(id),
    first_share INTEGER NOT NULL CHECK(first_share>=0), second_share INTEGER NOT NULL CHECK(second_share>=0)
);
CREATE INDEX partnership_transition_by_first ON partnership_transitions(first,year);
CREATE INDEX partnership_transition_by_second ON partnership_transitions(second,year);
"""


def childless_clause():
    """Childless clause."""
    return '''AND NOT EXISTS (SELECT 1 FROM household_members m
        WHERE m.household=h.id AND m.departed IS NULL AND m.role='child')
      AND NOT EXISTS (SELECT 1 FROM care_placements c WHERE c.household=h.id AND c.ended IS NULL)
      AND NOT EXISTS (SELECT 1 FROM household_members m JOIN away_residents a ON a.person=m.person
        WHERE m.household=h.id AND m.departed IS NULL)'''


def remit(db, person, amount):
    """Remit.

    Parameters: db, person, amount.
    """
    if amount <= 0:
        return
    db.execute('''INSERT INTO personal_savings(person,amount) VALUES(?,?) ON CONFLICT(person) DO UPDATE
        SET amount=personal_savings.amount+excluded.amount''', (person, amount))


def process(db, year, hid, reason, first, second, savings):
    """Process.

    Parameters: db, year, hid, reason, first, second, savings.
    """
    if reason == 'bereavement':
        left = savings
        right = 0
    else:
        left = (savings + 1) // 2
        right = savings - left
    if first is not None:
        remit(db, first, left)
    if second is not None:
        remit(db, second, right)
    db.execute('UPDATE households SET savings=0 WHERE id=?', (hid,))
    db.execute('UPDATE household_members SET departed=? WHERE household=? AND departed IS NULL', (year, hid))
    settle_household(db, year, hid)
    db.execute('INSERT INTO partnership_transitions VALUES(?,?,?,?,?,?,?)',
               (hid, year, reason, first, second, left, right))
    if reason == 'bereavement':
        record(db, year, 'widowed_household_closed', first,
               f'Left household #{hid} after bereavement and retained {left} coins')
    else:
        record(db, year, 'partners_separated', first,
               f'Household #{hid} separated; person #{second} kept {right} coins and #{first} kept {left}')


def bereaved(db, year):
    """Bereaved.

    Parameters: db, year.
    """
    survivors = db.execute('''SELECT h.id,living.id,h.savings FROM households h
        JOIN people living ON living.id=h.steward
        JOIN people partner ON partner.id=CASE WHEN living.id=h.founder THEN h.partner ELSE h.founder END
        WHERE h.dissolved IS NULL AND living.id IN (h.founder,h.partner)
          AND living.death IS NULL AND living.birth BETWEEN ?-47 AND ?-20
          AND partner.death IS NOT NULL AND partner.death<=?-3
          AND (h.id*437+?)%5=0 ''' + childless_clause() + ' ORDER BY h.id', (year, year, year, year)).fetchall()
    for hid, survivor, savings in survivors:
        process(db, year, hid, 'bereavement', survivor, None, savings)


def separations(db, year):
    """Separations.

    Parameters: db, year.
    """
    records = db.execute('''SELECT h.id,h.founder,h.partner,h.savings FROM households h
        JOIN people a ON a.id=h.founder JOIN people b ON b.id=h.partner
        JOIN social_bonds x ON x.first=min(a.id,b.id) AND x.second=max(a.id,b.id)
        WHERE h.dissolved IS NULL AND a.death IS NULL AND b.death IS NULL AND x.kind='estranged'
          AND x.since<=?-3 AND h.founded<=?-4 AND (h.id+?)%5=0 ''' +
                         childless_clause() + ' ORDER BY h.id', (year, year, year)).fetchall()
    for hid, first, second, savings in records:
        process(db, year, hid, 'separation', first, second, savings)


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    bereaved(db, year)
    separations(db, year)


def inspect(db, person):
    """Inspect.

    Parameters: db, person.
    """
    for home, year, reason, first, second, left, right in db.execute('''SELECT
        household,
        year,
        reason,
        first,
        second,
        first_share,
        second_share
    FROM partnership_transitions
        WHERE first=? OR second=? ORDER BY year DESC,household LIMIT 15''', (person, person)):
        print(
            f'Household #{home} | {reason} in year {year} | received {left if person==first else right} coins')
