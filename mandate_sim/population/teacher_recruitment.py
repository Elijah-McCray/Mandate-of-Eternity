"""Towns with closed schools can recruit eligible scribes over open roads."""

from mandate_sim.population.mobility import resident
from mandate_sim.economy import labor_capacity
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE teaching_offers(
    id INTEGER PRIMARY KEY, teacher INTEGER NOT NULL REFERENCES people(id),
    origin INTEGER NOT NULL REFERENCES settlements(id), vacancy INTEGER NOT NULL REFERENCES schools(id),
    offered INTEGER NOT NULL, due INTEGER NOT NULL, expires INTEGER NOT NULL,
    stipend INTEGER NOT NULL CHECK(stipend>0), closed INTEGER,
    outcome TEXT CHECK(outcome IN ('accepted','cancelled','expired')),
    reopened INTEGER UNIQUE REFERENCES schools(id),
    CHECK(expires>=due AND due>offered), CHECK((closed IS NULL)=(outcome IS NULL)),
    CHECK((outcome IS 'accepted')=(reopened IS NOT NULL))
);
CREATE UNIQUE INDEX pending_teaching_vacancy ON teaching_offers(vacancy) WHERE closed IS NULL;
CREATE UNIQUE INDEX pending_teaching_candidate ON teaching_offers(teacher) WHERE closed IS NULL;
CREATE INDEX scheduled_teaching_offers ON teaching_offers(due,id) WHERE closed IS NULL;
"""


AVAILABLE = """
    AND NOT EXISTS (SELECT 1 FROM household_members m WHERE m.person=p.id AND m.departed IS NULL)
    AND NOT EXISTS (SELECT 1 FROM people c WHERE c.death IS NULL AND c.birth>?-18
        AND c.mother=p.id)
    AND NOT EXISTS (SELECT 1 FROM people c WHERE c.death IS NULL AND c.birth>?-18
        AND c.father=p.id)
    AND NOT EXISTS (SELECT 1 FROM councils c WHERE c.leader=p.id)
    AND NOT EXISTS (SELECT 1 FROM schools s WHERE s.head=p.id AND s.closed IS NULL)
    AND NOT EXISTS (SELECT 1 FROM organizations o WHERE o.leader=p.id AND o.dissolved IS NULL)
    AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
    AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
    AND NOT EXISTS (SELECT 1 FROM employment_offers e WHERE e.person=p.id AND e.settled IS NULL)
"""


def vacancies(db, year):
    """Vacancies.

    Parameters: db, year.
    """
    return db.execute('''SELECT
        d.id,
        s.id,
        s.population
    FROM schools d JOIN settlements s ON s.id=d.settlement
        JOIN settlement_economy e ON e.settlement=s.id JOIN settlement_lodging l ON l.settlement=s.id
        WHERE d.closed BETWEEN ?-5 AND ? AND s.shortage=0 AND s.population>=90
          AND min(s.capacity,l.beds)>s.population AND e.treasury>=24
          AND NOT EXISTS (SELECT 1 FROM schools newer WHERE newer.settlement=s.id AND newer.id>d.id)
          AND NOT EXISTS (SELECT 1 FROM teaching_offers o WHERE o.vacancy=d.id
              AND (o.closed IS NULL OR o.closed>=?-2))
        ORDER BY d.closed,s.id''', (year, year, year)).fetchall()


def candidate(db, year, town):
    """Candidate.

    Parameters: db, year, town.
    """
    return db.execute(f'''WITH neighbors AS (
        SELECT CASE WHEN first=? THEN second ELSE first END origin,condition
        FROM roads WHERE (first=? OR second=?) AND opened<=? AND blocked_until<? AND condition>=40
    )
    SELECT p.id,p.home FROM neighbors n JOIN people p ON p.home=n.origin
        JOIN professions f ON f.person=p.id LEFT JOIN academic_profiles a ON a.person=p.id
    WHERE p.death IS NULL AND ?-p.birth BETWEEN 24 AND 68 AND f.profession='scribe'
      AND (f.qualified OR a.literacy>=55)
      AND NOT EXISTS (SELECT 1 FROM teaching_offers o WHERE o.teacher=p.id AND o.closed IS NULL)
      {AVAILABLE}
    ORDER BY n.condition DESC,coalesce(a.literacy,0)+p.comprehension DESC,p.id LIMIT 1''',
                      (town, town, town, year, year, year, year, year)).fetchone()


def commission(db, year):
    """Commission.

    Parameters: db, year.
    """
    for vacancy, town, population in vacancies(db, year):
        selected = candidate(db, year, town)
        if selected is None:
            continue
        teacher, origin = selected
        stipend = min(18, 8 + population // 140)
        if not db.execute('''UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?
            AND treasury>=?''', (stipend, town, stipend + 12)).rowcount:
            continue
        identity = db.execute('''INSERT INTO teaching_offers(teacher,origin,vacancy,offered,due,expires,stipend)
            VALUES(?,?,?,?,?,?,?)''', (teacher, origin, vacancy, year, year + 1, year + 3, stipend)).lastrowid
        record(db, year, 'teaching_offer', teacher,
               f'Teaching offer #{identity} to reopen a school at settlement #{town}')


def available(db, year, teacher, origin):
    """Available.

    Parameters: db, year, teacher, origin.
    """
    return db.execute(f'''SELECT 1 FROM people p JOIN professions f ON f.person=p.id
        WHERE p.id=? AND p.home=? AND p.death IS NULL AND f.profession='scribe'
          AND ?-p.birth<=72 {AVAILABLE}''', (teacher, origin, year, year, year)).fetchone() is not None


def reachable(db, year, origin, town):
    """Reachable.

    Parameters: db, year, origin, town.
    """
    return db.execute('''SELECT 1 FROM roads r JOIN settlements s ON s.id=?
        JOIN settlement_lodging l ON l.settlement=s.id
        WHERE r.first=min(?,s.id) AND r.second=max(?,s.id) AND r.opened<=?
          AND r.condition>=35 AND r.blocked_until<? AND s.shortage=0
          AND min(s.capacity,l.beds)>s.population AND NOT EXISTS (
              SELECT 1 FROM disasters d WHERE d.settlement=s.id AND d.resolved IS NULL)''',
                      (town, origin, origin, year, year)).fetchone() is not None


def appoint(db, year, teacher, origin, town, curriculum, stipend):
    """Appoint.

    Parameters: db, year, teacher, origin, town, curriculum, stipend.
    """
    db.execute('UPDATE people SET home=? WHERE id=?', (town, teacher))
    db.executemany('UPDATE settlements SET population=population+? WHERE id=?',
                   ((-1, origin), (1, town)))
    db.execute('''INSERT INTO personal_savings(person,amount) VALUES(?,?) ON CONFLICT(person)
        DO UPDATE SET amount=amount+excluded.amount''', (teacher, stipend))
    resident(db, teacher, origin, town, year, 'school appointment')
    return db.execute('''INSERT INTO schools(settlement,head,founded,curriculum) VALUES(?,?,?,?)''',
                      (town, teacher, year, curriculum)).lastrowid


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    offers = db.execute('''SELECT
        o.id,
        o.teacher,
        o.origin,
        d.settlement,
        d.curriculum,
        o.stipend,
        o.expires
    FROM teaching_offers o JOIN schools d ON d.id=o.vacancy
        WHERE o.closed IS NULL AND o.due<=? ORDER BY o.due,o.id''', (year,)).fetchall()
    for identity, teacher, origin, town, curriculum, stipend, expires in offers:
        filled = db.execute(
            'SELECT 1 FROM schools WHERE settlement=? AND closed IS NULL', (town,)).fetchone()
        school = None
        if filled or not available(db, year, teacher, origin):
            outcome = 'cancelled'
        elif year > expires:
            outcome = 'expired'
        elif reachable(db, year, origin, town) and labor_capacity.service_slots(
                db, year, [teacher], 'school instruction', 2):
            outcome = 'accepted'
            school = appoint(db, year, teacher, origin, town, curriculum, stipend)
            labor_capacity.record_service(db, year, teacher, 'school instruction',
                                          'teaching offer', identity, paid=True)
        else:
            continue
        if school is None:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (stipend, town))
        db.execute('UPDATE teaching_offers SET closed=?,outcome=?,reopened=? WHERE id=?',
                   (year, outcome, school, identity))
        detail = f', opened school #{school}' if school is not None else ', stipend returned'
        record(db, year, 'teaching_offer_' + outcome, teacher,
               f'Teaching offer #{identity} {outcome}{detail}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    settle(db, year)
    commission(db, year)


def inspect(db, town):
    """Inspect.

    Parameters: db, town.
    """
    for identity, pid, origin, vacancy, offered, expires, stipend, outcome, reopened in db.execute('''SELECT
        o.id,
        o.teacher,
        o.origin,
        o.vacancy,
        o.offered,
        o.expires,
        o.stipend,
        o.outcome,
        o.reopened
    FROM teaching_offers o JOIN schools d ON d.id=o.vacancy WHERE d.settlement=?
        ORDER BY o.offered DESC,o.id DESC LIMIT 20''', (town,)):
        status = outcome or f'open through {expires}'
        if reopened is not None:
            status += f', school #{reopened} reopened'
        print(f'Offer #{identity} | year {offered} | teacher #{pid} from #{origin} | vacancy #{vacancy}'
              f' | stipend {stipend} | {status}')
