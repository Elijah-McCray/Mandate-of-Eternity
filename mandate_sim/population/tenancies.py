"""Public housing leases, occupancy, rent and arrears."""

from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE housing_leases(
    id INTEGER PRIMARY KEY, project INTEGER NOT NULL REFERENCES housing_projects(id),
    household INTEGER NOT NULL REFERENCES households(id), began INTEGER NOT NULL,
    ended INTEGER, reason TEXT, rent INTEGER NOT NULL CHECK(rent>0),
    arrears INTEGER NOT NULL DEFAULT 0 CHECK(arrears>=0),
    CHECK((ended IS NULL)=(reason IS NULL))
);
CREATE UNIQUE INDEX one_household_lease ON housing_leases(household) WHERE ended IS NULL;
CREATE INDEX project_occupancy ON housing_leases(project) WHERE ended IS NULL;
CREATE TABLE lease_payments(
    lease INTEGER NOT NULL REFERENCES housing_leases(id), year INTEGER NOT NULL,
    charged INTEGER NOT NULL CHECK(charged>=0), paid INTEGER NOT NULL CHECK(paid>=0),
    PRIMARY KEY(lease,year)
);
"""


def close(db, lease, year, reason):
    """Close.

    Parameters: db, lease, year, reason.
    """
    db.execute('UPDATE housing_leases SET ended=?,reason=? WHERE id=? AND ended IS NULL',
               (year, reason, lease))


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT l.id,l.project,l.household,l.rent,l.arrears,h.home,h.savings,h.dissolved,
        p.settlement,p.closed,p.beds*p.condition/100,
        (SELECT count(*) FROM household_members m JOIN people x ON x.id=m.person
         WHERE m.household=h.id AND m.departed IS NULL AND x.death IS NULL)
        FROM housing_leases l JOIN households h ON h.id=l.household JOIN housing_projects p ON p.id=l.project
        WHERE l.ended IS NULL ORDER BY l.project,l.began,l.id''').fetchall()
    occupied = {}
    for lease, project, household, rent, arrears, home, savings, dissolved, town, closed, beds, members in rows:
        reason = None
        if dissolved is not None or not members:
            reason = 'household dissolved'
        elif closed is not None or home != town:
            reason = 'housing closed or household moved'
        elif occupied.get(project, 0) + members > beds:
            reason = 'capacity reduced'
        elif arrears >= rent * 3:
            reason = 'lease expired in arrears'
        if reason:
            close(db, lease, year, reason)
            record(db, year, 'lease_ended', None, f'Lease #{lease}: {reason}')
            continue
        occupied[project] = occupied.get(project, 0) + members
        charged = rent + arrears
        paid = min(charged, savings)
        if paid:
            db.execute('UPDATE households SET savings=savings-? WHERE id=?', (paid, household))
            db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (paid, town))
        db.execute('UPDATE housing_leases SET arrears=? WHERE id=?', (charged - paid, lease))
        db.execute('INSERT INTO lease_payments VALUES(?,?,?,?)', (lease, year, rent, paid))


def allocate(db, year):
    """Allocate.

    Parameters: db, year.
    """
    projects = db.execute('''SELECT id,settlement,beds*condition/100,condition FROM housing_projects
        WHERE finished IS NOT NULL AND closed IS NULL AND condition>=25 ORDER BY settlement,id''').fetchall()
    for project, town, beds, condition in projects:
        used = db.execute('''SELECT coalesce(sum((SELECT count(*) FROM household_members m JOIN people p ON p.id=m.person
            WHERE m.household=l.household AND m.departed IS NULL AND p.death IS NULL)),0)
            FROM housing_leases l WHERE l.project=? AND l.ended IS NULL''', (project,)).fetchone()[0]
        room = beds - used
        if room <= 0:
            continue
        candidates = db.execute('''SELECT h.id,h.savings,count(m.person),h.founded FROM households h
            JOIN household_members m ON m.household=h.id AND m.departed IS NULL
            JOIN people p ON p.id=m.person AND p.death IS NULL
            WHERE h.home=? AND h.dissolved IS NULL AND NOT EXISTS(
                SELECT 1 FROM housing_leases l WHERE l.household=h.id AND l.ended IS NULL)
              AND NOT EXISTS(SELECT 1 FROM housing_leases l WHERE l.household=h.id
                  AND l.reason='lease expired in arrears' AND l.ended>=?)
            GROUP BY h.id ORDER BY h.savings/count(m.person),h.founded,h.id''', (town, year - 3)).fetchall()
        for household, savings, members, _ in candidates:
            rent = max(1, (members + 1) // 2 + int(condition >= 75))
            if members > room or savings < rent:
                continue
            lease = db.execute('''INSERT INTO housing_leases(project,household,began,rent) VALUES(?,?,?,?)''',
                               (project, household, year, rent)).lastrowid
            room -= members
            record(db, year, 'lease_started', None,
                   f'Household #{household} leased housing #{project} under lease #{lease}')
            if not room:
                break


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    maintain(db, year)
    allocate(db, year)


def inspect(db, settlement, page=1):
    """Inspect.

    Parameters: db, settlement, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for lease, project, household, began, ended, reason, rent, arrears in db.execute('''SELECT
        l.id,
        l.project,
        l.household,
        l.began,
        l.ended,
        l.reason,
        l.rent,
        l.arrears
    FROM housing_leases l JOIN housing_projects p ON p.id=l.project
        WHERE p.settlement=? ORDER BY l.began DESC,l.id DESC LIMIT 15 OFFSET ?''', (settlement, (page - 1) * 15)):
        print(f'Lease #{lease} | project #{project} | household #{household} | began {began} '
              f'| rent {rent} | arrears {arrears} | {reason or "active"}')
        for year, charged, paid in db.execute('''SELECT
            year,
            charged,
            paid
        FROM lease_payments WHERE lease=?
            ORDER BY year DESC LIMIT 3''', (lease,)):
            print(f'  {year}: rent {charged}, paid {paid} including arrears')
