"""Household membership, parent selection, succession and joint relocation."""

from mandate_sim.world.civilization import recount, record
from mandate_sim.population.mobility import household as track_move
from mandate_sim.world.rules import get
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE households(
    id INTEGER PRIMARY KEY, home INTEGER NOT NULL REFERENCES settlements(id),
    founder INTEGER NOT NULL REFERENCES people(id), partner INTEGER NOT NULL REFERENCES people(id),
    steward INTEGER REFERENCES people(id), founded INTEGER NOT NULL, dissolved INTEGER,
    savings INTEGER NOT NULL DEFAULT 0 CHECK(savings>=0), CHECK(founder<>partner)
);
CREATE INDEX active_households_by_home ON households(home,id) WHERE dissolved IS NULL;
CREATE INDEX households_founded ON households(founded,id);
CREATE TABLE household_members(
    household INTEGER NOT NULL REFERENCES households(id), person INTEGER NOT NULL REFERENCES people(id),
    role TEXT NOT NULL CHECK(role IN ('partner','child')), joined INTEGER NOT NULL, departed INTEGER,
    PRIMARY KEY(household,person)
);
CREATE UNIQUE INDEX current_household ON household_members(person) WHERE departed IS NULL;
CREATE INDEX household_members_by_person ON household_members(person,joined);
CREATE TABLE household_moves(
    household INTEGER NOT NULL REFERENCES households(id), year INTEGER NOT NULL,
    origin INTEGER NOT NULL REFERENCES settlements(id), destination INTEGER NOT NULL REFERENCES settlements(id),
    members INTEGER NOT NULL, PRIMARY KEY(household,year)
);
CREATE TABLE household_estates(
    household INTEGER NOT NULL REFERENCES households(id), recipient INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, amount INTEGER NOT NULL CHECK(amount>0), PRIMARY KEY(household,recipient)
);
CREATE TABLE personal_savings(
    person INTEGER PRIMARY KEY REFERENCES people(id), amount INTEGER NOT NULL CHECK(amount>=0)
);
CREATE TABLE household_consent_records(
    id INTEGER PRIMARY KEY, year INTEGER NOT NULL, first_person INTEGER NOT NULL REFERENCES people(id),
    second_person INTEGER NOT NULL REFERENCES people(id), home INTEGER NOT NULL REFERENCES settlements(id),
    first_consent INTEGER NOT NULL CHECK(first_consent IN (0,1)), second_consent INTEGER NOT NULL CHECK(second_consent IN (0,1)),
    resource_ready INTEGER NOT NULL CHECK(resource_ready IN (0,1)), outcome TEXT NOT NULL CHECK(outcome IN ('formed','declined','deferred')),
    UNIQUE(year,first_person,second_person), CHECK(first_person<>second_person)
);
CREATE INDEX household_consent_by_person ON household_consent_records(first_person,year DESC,id DESC);
CREATE INDEX household_consent_by_second ON household_consent_records(second_person,year DESC,id DESC);
"""


def update_membership(db, year):
    """Archive deaths and adult departures, then settle affected households."""
    changed = db.execute('''UPDATE household_members SET departed=?
        WHERE departed IS NULL AND (
            person IN (SELECT id FROM people WHERE death=?)
            OR (role='child' AND person IN (
                SELECT id FROM people WHERE death IS NULL AND birth=?
            ))
        ) RETURNING household''', (year, year, year - 18)).fetchall()
    for hid in sorted({row[0] for row in changed}):
        settle_household(db, year, hid)


def settle_household(db, year, hid):
    """Settle household.

    Parameters: db, year, hid.
    """
    household = db.execute('''SELECT
        steward,
        savings,
        founder,
        partner
    FROM households WHERE id=? AND dissolved IS NULL''', (hid,)).fetchone()
    if household is None:
        return
    old_steward, savings, first, second = household
    living = db.execute('''SELECT m.person FROM household_members m JOIN people p ON p.id=m.person
        WHERE m.household=? AND m.departed IS NULL AND p.death IS NULL
        ORDER BY m.person=? DESC,p.birth,p.id LIMIT 1''', (hid, old_steward)).fetchone()
    if living:
        if living[0] != old_steward:
            db.execute('UPDATE households SET steward=? WHERE id=?', (living[0], hid))
            record(db, year, 'household_succession', living[0], f'Took charge of household #{hid}')
        return
    distribute_estate(db, year, hid, first, second, savings)
    db.execute('UPDATE households SET steward=NULL,dissolved=?,savings=0 WHERE id=?', (year, hid))
    record(db, year, 'household_closed', old_steward, f'Household #{hid} closed')


def distribute_estate(db, year, hid, first, second, savings):
    """Distribute estate.

    Parameters: db, year, hid, first, second, savings.
    """
    from mandate_sim.population import household_wills

    if not savings:
        return
    savings = household_wills.cash_share(db, hid, year, savings)
    heirs = db.execute('''SELECT id FROM people WHERE death IS NULL AND id IN (
        SELECT id FROM people WHERE mother IN (?,?)
        UNION SELECT id FROM people WHERE father IN (?,?)
    ) ORDER BY birth,id''', (first, second, first, second)).fetchall()
    if not heirs:
        home = db.execute('SELECT home FROM households WHERE id=?', (hid,)).fetchone()[0]
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                   (savings, home))
        record(db, year, 'estate_to_town', None,
               f'Household #{hid} left {savings:,} coins to settlement #{home}')
        return
    share, remainder = divmod(savings, len(heirs))
    for position, (heir,) in enumerate(heirs):
        amount = share + (position < remainder)
        if amount:
            household_wills.pay(db, hid, heir, year, amount)
            record(db, year, 'inheritance', heir,
                   f'Inherited {amount:,} coins from household #{hid}')


def close_kin(mother, father):
    """Reject parents, siblings, and first cousins with recorded ancestry."""
    first, first_mother, first_father, *first_grandparents = mother
    second, second_mother, second_father, *second_grandparents = father
    first_parents = {first_mother, first_father} - {None}
    second_parents = {second_mother, second_father} - {None}
    first_family = first_parents | (set(first_grandparents) - {None})
    second_family = second_parents | (set(second_grandparents) - {None})
    return second in first_family or first in second_family or bool(first_family & second_family)


def form_partnerships(db, year, salt):
    """Recruit local adults in a bounded batch without rewriting legacy families."""
    db.execute('''CREATE TEMP TABLE IF NOT EXISTS courtships(
        home INTEGER, mother INTEGER, father INTEGER, PRIMARY KEY(mother)
    )''')
    db.execute('DELETE FROM courtships')
    db.execute('''INSERT INTO courtships
        WITH candidates AS (
            SELECT p.id,p.home,p.sex, row_number() OVER (
                PARTITION BY p.home,p.sex
                ORDER BY (p.id*48271 + p.id*p.sex*13859 + ?*69621)%2147483647,p.id
            ) AS position
            FROM people p JOIN settlements s ON s.id=p.home
            WHERE p.death IS NULL AND s.shortage=0 AND ?-p.birth BETWEEN 18 AND 47
              AND (p.id*16807+?*7919)%100<32
              AND NOT EXISTS (SELECT 1 FROM household_members m
                              WHERE m.person=p.id AND m.departed IS NULL)
        )
        SELECT f.home,f.id,m.id FROM candidates f JOIN candidates m USING(home,position)
        JOIN settlements s ON s.id=f.home
        WHERE f.sex=0 AND m.sex=1 AND f.position<=max(2,s.population/42)
    ''', (salt, year, salt))
    pairs = db.execute('''SELECT
        c.home,
        a.id,
        a.mother,
        a.father,
        am.mother,
        am.father,
        af.mother,
        af.father,
        b.id,
        b.mother,
        b.father,
        bm.mother,
        bm.father,
        bf.mother,
        bf.father
    FROM courtships c JOIN people a ON a.id=c.mother JOIN people b ON b.id=c.father
        LEFT JOIN people am ON am.id=a.mother LEFT JOIN people af ON af.id=a.father
        LEFT JOIN people bm ON bm.id=b.mother LEFT JOIN people bf ON bf.id=b.father
        WHERE abs(a.birth-b.birth)<=18 ORDER BY c.home,c.mother''').fetchall()
    accepted = []
    for pair in pairs:
        home, first, first_mother, first_father, *tail = pair
        # The second person's id follows their four ancestry fields.
        second = tail[4]
        second_mother, second_father, *ancestry = tail[5:]
        if close_kin((first, first_mother, first_father, *tail[:4]),
                     (second, second_mother, second_father, *ancestry)):
            continue
        savings = db.execute('''SELECT coalesce((SELECT sum(amount) FROM personal_savings WHERE person IN (?,?)),0)
            + coalesce((SELECT sum(max(0,savings-debt)) FROM household_budgets WHERE head_person IN (?,?)),0)''',
            (first, second, first, second)).fetchone()[0]
        # Each adult receives an independently seeded consent decision.  A pair
        # with no start-up resources is recorded as deferred rather than silently
        # becoming a household merely because demographic capacity exists.
        first_yes = int(rng_for(salt, 'household-consent', year, first, second).randrange(100) < 72)
        second_yes = int(rng_for(salt, 'household-consent', year, second, first).randrange(100) < 72)
        ready = int(savings >= 8)
        outcome = 'formed' if first_yes and second_yes and ready else ('deferred' if first_yes and second_yes else 'declined')
        db.execute('''INSERT OR IGNORE INTO household_consent_records
                      (year,first_person,second_person,home,first_consent,second_consent,resource_ready,outcome)
                      VALUES(?,?,?,?,?,?,?,?)''',
                   (year, first, second, home, first_yes, second_yes, ready, outcome))
        if outcome == 'formed':
            accepted.append((home, first, second))
    db.executemany('INSERT INTO households(home,founder,partner,steward,founded) VALUES(?,?,?,?,?)',
                   ((home, first, second, first, year) for home, first, second in accepted))
    db.execute('''INSERT INTO household_members
        SELECT id,founder,'partner',founded,NULL FROM households WHERE founded=?
        UNION ALL SELECT id,partner,'partner',founded,NULL FROM households WHERE founded=?''',
               (year, year))
    for household, person, personal, budget in db.execute('''SELECT m.household,m.person,
        coalesce(s.amount,0),coalesce(max(0,b.savings-b.debt),0) FROM household_members m
        LEFT JOIN personal_savings s ON s.person=m.person LEFT JOIN household_budgets b ON b.head_person=m.person
        JOIN households h ON h.id=m.household WHERE h.founded=? AND m.joined=? AND m.role='partner'
        ORDER BY m.household,m.person''',(year,year)).fetchall():
        cash=min(20,personal)
        extra=min(20-cash,budget)
        if cash:
            db.execute('UPDATE personal_savings SET amount=amount-? WHERE person=?',(cash,person))
        if extra:
            db.execute('UPDATE household_budgets SET savings=savings-? WHERE head_person=?',(extra,person))
        db.execute('UPDATE households SET savings=savings+? WHERE id=?',(cash+extra,household))
    db.execute('''INSERT INTO events(year,kind,person,detail)
        SELECT ?, 'household_formed',founder,'Household #'||id||' formed with person #'||partner
        FROM households WHERE founded=? ORDER BY id''', (year, year))


def pair_parents(db, year, salt):
    """Pair parents.

    Parameters: db, year, salt.
    """
    db.execute('CREATE TEMP TABLE IF NOT EXISTS parents(mother INTEGER, father INTEGER)')
    db.execute('DELETE FROM parents')
    db.execute('''INSERT INTO parents
        WITH residents AS (
            SELECT home,count(*) population,sum(?-birth<16) children
            FROM people WHERE death IS NULL GROUP BY home
        ), quotas AS (
            SELECT s.id,max(0,min(((s.capacity-r.population+20)/21+r.population/84)*?/100,
                (s.capacity*29+99)/100-r.children)) wanted
            FROM settlements s JOIN residents r ON r.home=s.id
            WHERE s.shortage=0 AND r.population<s.capacity*103/100+1
        ), eligible AS (
            SELECT h.founder,h.partner,h.home,row_number() OVER (
                PARTITION BY h.home ORDER BY (h.id*48271+?*69621)%2147483647,h.id
            ) AS position
            FROM households h JOIN people m ON m.id=h.founder JOIN people f ON f.id=h.partner
            JOIN household_members mm ON mm.household=h.id AND mm.person=m.id
                 AND mm.role='partner' AND mm.departed IS NULL
            JOIN household_members fm ON fm.household=h.id AND fm.person=f.id
                 AND fm.role='partner' AND fm.departed IS NULL
            JOIN quotas q ON q.id=h.home AND q.wanted>0
            WHERE h.dissolved IS NULL AND m.death IS NULL AND f.death IS NULL
              AND m.home=h.home AND f.home=h.home
              AND h.savings>=4
              AND ?-m.birth BETWEEN 18 AND 44 AND ?-f.birth BETWEEN 18 AND 58
              AND NOT EXISTS (SELECT 1 FROM illness_episodes i
                  WHERE i.person IN (m.id,f.id) AND i.resolved IS NULL)
              AND NOT EXISTS (SELECT 1 FROM people c WHERE c.mother=m.id AND c.birth>=?-2)
        )
        SELECT e.founder,e.partner FROM eligible e JOIN quotas q ON q.id=e.home
        WHERE e.position<=q.wanted''', (year, get(db, 'birth-rate'), salt, year, year, year))


def register_births(db, last_person, year):
    """Register births.

    Parameters: db, last_person, year.
    """
    db.execute('''INSERT INTO household_members
        SELECT m.household,p.id,'child',?,NULL FROM people p
        JOIN household_members m ON m.person=p.mother AND m.departed IS NULL
        WHERE p.id>? ORDER BY p.id''', (year, last_person))


def migrate(db, year, salt):
    """Move a whole household before independent adults are considered."""
    recount(db)
    towns = {(x, y): [sid, pop, capacity, shortage] for sid, x, y, pop, capacity, shortage in db.execute(
        '''SELECT s.id,s.x,s.y,s.population,min(s.capacity,h.beds),s.shortage
           FROM settlements s JOIN settlement_lodging h ON h.settlement=s.id ORDER BY s.id''')}
    for (x, y), town in towns.items():
        sid, pop, capacity, shortage = town
        if not shortage and pop <= capacity:
            continue
        neighbors = [towns[pos]
                     for pos in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)) if pos in towns]
        if not neighbors:
            continue
        destination = max(neighbors, key=lambda item: item[2] - item[1] if not item[3] else -1)
        room = min(destination[2] - destination[1], max(3, pop // 160))
        if destination[3] or room <= 0:
            continue
        candidates = db.execute('''SELECT
            id,
            steward
        FROM households WHERE home=? AND dissolved IS NULL
            AND NOT EXISTS (SELECT 1 FROM evacuation_placements e WHERE e.household=households.id AND e.ended IS NULL)
            AND (id*7919+?)%11=0 AND NOT EXISTS (
                SELECT 1 FROM household_members m JOIN away_residents x ON x.person=m.person
                WHERE m.household=households.id AND m.departed IS NULL)
            ORDER BY id LIMIT ?''', (sid, salt, room)).fetchall()
        for hid, steward in candidates:
            size = db.execute('SELECT count(*) FROM household_members WHERE household=? AND departed IS NULL',
                              (hid,)).fetchone()[0]
            if size > room:
                continue
            db.execute('UPDATE households SET home=? WHERE id=?', (destination[0], hid))
            db.execute('''UPDATE people SET home=? WHERE id IN (
                SELECT person FROM household_members WHERE household=? AND departed IS NULL
            )''', (destination[0], hid))
            db.execute('INSERT INTO household_moves VALUES(?,?,?,?,?)',
                       (hid, year, sid, destination[0], size))
            track_move(db, hid, sid, destination[0], year, 'household relocation')
            record(db, year, 'household_moved', steward,
                   f'Household #{hid} moved {size} residents from settlement #{sid} to #{destination[0]}')
            town[1] -= size
            destination[1] += size
            room -= size


def inspect_person(db, pid):
    """Inspect person.

    Parameters: db, pid.
    """
    for hid, role, joined, departed in db.execute('''SELECT
        household,
        role,
        joined,
        departed
    FROM household_members WHERE person=? ORDER BY joined DESC,household DESC''', (pid,)):
        print(f'Household #{hid} | {role} since {joined}' +
              (f' until {departed}' if departed else ''))
    balance = db.execute('SELECT amount FROM personal_savings WHERE person=?', (pid,)).fetchone()
    if balance:
        print(f'Personal inheritance savings {balance[0]:,} coins')


def inspect(db, hid):
    """Inspect.

    Parameters: db, hid.
    """
    row = db.execute('''SELECT
        h.founded,
        h.dissolved,
        h.steward,
        h.savings,
        s.name
    FROM households h JOIN settlements s ON s.id=h.home WHERE h.id=?''', (hid,)).fetchone()
    if row is None:
        print('No such household.')
        return
    founded, dissolved, steward, savings, home = row
    print(f'Household #{hid} | {home} | formed {founded} | savings {savings:,} coins' +
          (f' | dissolved {dissolved}' if dissolved is not None else f' | steward #{steward}'))
    for pid, name, role, joined, departed in db.execute('''SELECT
        p.id,
        p.name,
        m.role,
        m.joined,
        m.departed
    FROM household_members m JOIN people p ON p.id=m.person WHERE m.household=?
            ORDER BY m.joined,p.id''', (hid,)):
        print(f'  #{pid} {name} | {role} since {joined}' +
              (f' until {departed}' if departed else ''))
    for year, origin, destination, size in db.execute('''SELECT
        year,
        origin,
        destination,
        members
    FROM household_moves WHERE household=? ORDER BY year''', (hid,)):
        print(f'  Year {year} | moved {size} residents from settlement #{origin} to #{destination}')
    for pid, year, amount in db.execute('''SELECT
        recipient,
        year,
        amount
    FROM household_estates
            WHERE household=? ORDER BY recipient''', (hid,)):
        print(f'  Year {year} | person #{pid} inherited {amount:,} coins')
