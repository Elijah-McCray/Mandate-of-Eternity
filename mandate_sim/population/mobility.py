"""Resident relocation records and funded regional recruitment."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE resident_moves(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    origin INTEGER NOT NULL REFERENCES settlements(id), destination INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, reason TEXT NOT NULL, household INTEGER REFERENCES households(id),
    CHECK(origin<>destination)
);
CREATE INDEX resident_move_history ON resident_moves(person,year,id);
CREATE INDEX arrivals_by_town ON resident_moves(destination,year);
CREATE INDEX departures_by_town ON resident_moves(origin,year);
CREATE TABLE employment_offers(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    origin INTEGER NOT NULL REFERENCES settlements(id), destination INTEGER NOT NULL REFERENCES settlements(id),
    profession TEXT NOT NULL, offered INTEGER NOT NULL, due INTEGER NOT NULL,
    stipend INTEGER NOT NULL CHECK(stipend>=0), settled INTEGER,
    result TEXT CHECK(result IN ('accepted','cancelled')), CHECK(origin<>destination)
);
CREATE UNIQUE INDEX active_employment_offer ON employment_offers(person) WHERE settled IS NULL;
CREATE INDEX job_offer_schedule ON employment_offers(due,id) WHERE settled IS NULL;
"""


PRIORITIES = {'roads': 'merchant', 'workshops': 'artisan',
              'clinics': 'healer', 'granaries': 'farmer'}


def resident(db, pid, origin, destination, year, reason, household=None):
    """Resident.

    Parameters: db, pid, origin, destination, year, reason, household.
    """
    db.execute('''INSERT INTO resident_moves(person,origin,destination,year,reason,household)
        VALUES(?,?,?,?,?,?)''', (pid, origin, destination, year, reason, household))


def household(db, hid, origin, destination, year, reason):
    """Household.

    Parameters: db, hid, origin, destination, year, reason.
    """
    db.execute('''INSERT INTO resident_moves(person,origin,destination,year,reason,household)
        SELECT person,?,?,?,?,? FROM household_members WHERE household=? AND departed IS NULL ORDER BY person''',
               (origin, destination, year, reason, hid, hid))


def relocate_household(db, hid, origin, destination, year, size, reason):
    """Relocate household.

    Parameters: db, hid, origin, destination, year, size, reason.
    """
    db.execute('UPDATE households SET home=? WHERE id=?', (destination, hid))
    db.execute('''UPDATE people SET home=? WHERE id IN (
        SELECT person FROM household_members WHERE household=? AND departed IS NULL)''', (destination, hid))
    db.executemany('UPDATE settlements SET population=population+? WHERE id=?',
                   ((-size, origin), (size, destination)))
    db.execute('INSERT INTO household_moves VALUES(?,?,?,?,?)',
               (hid, year, origin, destination, size))
    household(db, hid, origin, destination, year, reason)
    from mandate_sim.runtime import dependencies, scheduler
    workers = db.execute("""SELECT DISTINCT r.person FROM practice_reservations r
        JOIN household_members m ON m.person=r.person JOIN work_orders w ON w.id=r.owner_id
        WHERE m.household=? AND m.departed IS NULL AND r.owner_type='work'
          AND r.released IS NULL AND w.status='active' ORDER BY r.person""", (hid,)).fetchall()
    for person, in workers:
        dependencies.publish(db, 'person', person, scheduler.year_tick(year), 'household relocated')


def neighbors(db, home, year):
    """Neighbors.

    Parameters: db, home, year.
    """
    return db.execute('''WITH routes AS (
        SELECT CASE WHEN first=? THEN second ELSE first END source,condition FROM roads
        WHERE (first=? OR second=?) AND blocked_until<? AND condition>=35
    )
    SELECT r.source,t.population FROM routes r JOIN settlements t ON t.id=r.source
    WHERE t.population>=55 ORDER BY r.condition DESC,t.population DESC,t.id''', (home, home, home, year)).fetchall()


def choose_worker(db, year, home, trade):
    """Choose worker.

    Parameters: db, year, home, trade.
    """
    return db.execute('''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND p.birth BETWEEN ?-42 AND ?-20 AND f.profession=?
          AND NOT EXISTS (SELECT 1 FROM household_members m WHERE m.person=p.id AND m.departed IS NULL)
          AND NOT EXISTS (SELECT 1 FROM people child WHERE child.mother=p.id AND child.death IS NULL
              AND child.birth>=?-17)
          AND NOT EXISTS (SELECT 1 FROM people child WHERE child.father=p.id AND child.death IS NULL
              AND child.birth>=?-17)
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM councils c WHERE c.leader=p.id)
          AND NOT EXISTS (SELECT 1 FROM employment_offers o WHERE o.person=p.id AND
              (o.settled IS NULL OR o.settled>=?-10))
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY f.qualified DESC,p.loyalty,p.ambition DESC,p.id LIMIT 1''',
                      (home, year, year, trade, year, year, year)).fetchone()


def post(db, year):
    """Post.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT
        s.id,
        s.capacity,
        s.population,
        c.policy,
        e.treasury
    FROM settlements s
        JOIN councils c ON c.settlement=s.id JOIN settlement_economy e ON e.settlement=s.id
        WHERE s.shortage=0 AND s.population>=50 AND s.capacity-s.population>=12 AND c.leader IS NOT NULL
          AND (s.id+?)%5=0 AND e.treasury>=8 ORDER BY s.id''', (year,)).fetchall()
    for home, capacity, population, policy, cash in candidates:
        trade = PRIORITIES[policy]
        recent = db.execute('''SELECT 1 FROM employment_offers WHERE destination=? AND offered>=?''',
                            (home, year - 3)).fetchone()
        if recent:
            continue
        for source, neighbors_population in neighbors(db, home, year):
            if neighbors_population < population // 3:
                continue
            candidate = choose_worker(db, year, source, trade)
            if not candidate:
                continue
            amount = min(12, 4 + (capacity - population) // 100)
            if not db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                              (amount, home, amount)).rowcount:
                break
            pid = candidate[0]
            offer = db.execute('''INSERT INTO employment_offers(person,origin,destination,profession,offered,due,stipend)
                VALUES(?,?,?,?,?,?,?)''', (pid, source, home, trade, year, year + 1, amount)).lastrowid
            record(db, year, 'employment_offered', pid,
                   f'Offer #{offer} invited a {trade} to settlement #{home}')
            break


def offered_destination(db, pid, home, origin, year):
    """Offered destination.

    Parameters: db, pid, home, origin, year.
    """
    return db.execute('''SELECT 1 FROM people p JOIN settlements s ON s.id=? JOIN roads r
        ON r.first=min(p.home,s.id) AND r.second=max(p.home,s.id)
        WHERE p.id=? AND p.death IS NULL AND p.home=? AND s.shortage=0 AND s.population<s.capacity
          AND r.condition>=30 AND r.blocked_until<?
          AND NOT EXISTS (SELECT 1 FROM household_members m WHERE m.person=p.id AND m.departed IS NULL)
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)''',
                      (home, pid, origin, year)).fetchone() is not None


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    for offer, pid, origin, home, trade, amount in db.execute('''SELECT
        id,
        person,
        origin,
        destination,
        profession,
        stipend
    FROM employment_offers WHERE settled IS NULL AND due<=? ORDER BY id''', (year,)).fetchall():
        affirmed = offered_destination(db, pid, home, origin, year)
        if affirmed:
            db.execute('UPDATE people SET home=? WHERE id=?', (home, pid))
            db.execute('UPDATE settlements SET population=population+1 WHERE id=?', (home,))
            db.execute('UPDATE settlements SET population=population-1 WHERE id=?', (origin,))
            db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person) DO UPDATE SET
                amount=personal_savings.amount+excluded.amount''', (pid, amount))
            resident(db, pid, origin, home, year, 'employment')
            record(db, year, 'employment_accepted', pid,
                   f'Accepted offer #{offer}, moving to #{home} to work as {trade}')
        else:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (amount, home))
            record(db, year, 'employment_cancelled', pid,
                   f'Employment offer #{offer} expired; stipend returned')
        db.execute('UPDATE employment_offers SET settled=?,result=? WHERE id=?',
                   (year, 'accepted' if affirmed else 'cancelled', offer))


def history(db, pid):
    """History.

    Parameters: db, pid.
    """
    for year, origin, home, kind, hid in db.execute('''SELECT
        year,
        origin,
        destination,
        reason,
        household
    FROM resident_moves
        WHERE person=? ORDER BY year DESC,id DESC LIMIT 25''', (pid,)):
        print(f'Year {year} | #{origin} to #{home} | {kind}' +
              (f' | household #{hid}' if hid else ''))
    for identity, year, target, job, status in db.execute('''SELECT
        id,
        offered,
        destination,
        profession,
        result
    FROM employment_offers WHERE person=? ORDER BY offered DESC,id DESC LIMIT 12''', (pid,)):
        print(f'Offer #{identity} in year {year} | settlement #{target} | {job} | {status or "pending"}')


def town(db, sid, year):
    """Town.

    Parameters: db, sid, year.
    """
    for row in db.execute('''SELECT year,sum(destination=?),sum(origin=?) FROM resident_moves
        WHERE (destination=? OR origin=?) AND year>=? GROUP BY year ORDER BY year DESC LIMIT 20''',
                          (sid, sid, sid, sid, year - 30)):
        print(f'Year {row[0]} | {row[1]:,} arrivals | {row[2]:,} departures')
