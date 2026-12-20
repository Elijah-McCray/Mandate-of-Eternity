"""Care placements that preserve biological ancestry and household history."""

from mandate_sim.world.civilization import record
from mandate_sim.population.households import settle_household


SCHEMA = """
CREATE TABLE care_placements(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    guardian INTEGER REFERENCES people(id), household INTEGER REFERENCES households(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    previous_household INTEGER REFERENCES households(id), began INTEGER NOT NULL,
    ended INTEGER, reason TEXT NOT NULL
);
CREATE UNIQUE INDEX current_child_placement ON care_placements(person) WHERE ended IS NULL;
CREATE INDEX guardian_placements ON care_placements(guardian,began,id);
CREATE TABLE public_care(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    dependents INTEGER NOT NULL, stipend INTEGER NOT NULL, PRIMARY KEY(settlement,year)
);
CREATE TABLE adoption_records(
    id INTEGER PRIMARY KEY,
    child INTEGER NOT NULL REFERENCES people(id),
    guardian INTEGER NOT NULL REFERENCES people(id),
    household INTEGER NOT NULL REFERENCES households(id),
    placement INTEGER NOT NULL UNIQUE REFERENCES care_placements(id),
    year INTEGER NOT NULL,
    child_assent INTEGER NOT NULL CHECK(child_assent IN (0,1)),
    guardian_consent INTEGER NOT NULL CHECK(guardian_consent IN (0,1)),
    status TEXT NOT NULL CHECK(status IN ('completed','declined','deferred')),
    UNIQUE(child,guardian,placement), CHECK(child<>guardian)
);
CREATE INDEX adoption_by_child ON adoption_records(child,year DESC);
CREATE INDEX adoption_by_guardian ON adoption_records(guardian,year DESC);
"""


def close_invalid(db, year):
    """Close invalid.

    Parameters: db, year.
    """
    db.execute('''UPDATE care_placements SET ended=? WHERE ended IS NULL AND EXISTS (
        SELECT 1 FROM people child LEFT JOIN people adult ON adult.id=care_placements.guardian
        WHERE child.id=care_placements.person AND (child.death IS NOT NULL OR ?-child.birth>=18
          OR adult.death IS NOT NULL OR adult.home<>child.home)
    )''', (year, year))


def pending(db, year):
    """Pending.

    Parameters: db, year.
    """
    return db.execute('''SELECT
        p.id,
        p.home,
        p.mother,
        p.father,
        m.household
    FROM people p
        LEFT JOIN people mother ON mother.id=p.mother LEFT JOIN people father ON father.id=p.father
        LEFT JOIN household_members m ON m.person=p.id AND m.departed IS NULL
        WHERE p.death IS NULL AND ?-p.birth BETWEEN 0 AND 17 AND p.home IS NOT NULL
        AND p.mother IS NOT NULL AND p.father IS NOT NULL AND mother.death IS NOT NULL AND father.death IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM care_placements c WHERE c.person=p.id AND c.ended IS NULL
                            AND (c.guardian IS NOT NULL OR c.began>=?-2))
        AND NOT EXISTS (SELECT 1 FROM household_members k JOIN people adult ON adult.id=k.person
            WHERE k.household=m.household AND k.departed IS NULL AND adult.death IS NULL AND ?-adult.birth>=18)
        ORDER BY p.home,p.mother,p.father,p.id''', (year, year, year)).fetchall()


def guardian_for(db, year, child, sid, mother, father, sibling_home):
    """Guardian for.

    Parameters: db, year, child, sid, mother, father, sibling_home.
    """
    return db.execute('''WITH kin(person,priority) AS (
        SELECT id,1 FROM people WHERE mother=? OR father=?
        UNION SELECT p.mother,2 FROM people p WHERE p.id IN (?,?)
        UNION SELECT p.father,2 FROM people p WHERE p.id IN (?,?)
        UNION SELECT relative.id,3 FROM people parent JOIN people relative
            ON (parent.mother IS NOT NULL AND relative.mother=parent.mother)
                OR (parent.father IS NOT NULL AND relative.father=parent.father)
            WHERE parent.id IN (?,?)
    )
    SELECT p.id,m.household,min(k.priority) FROM kin k JOIN people p ON p.id=k.person
    JOIN household_members m ON m.person=p.id AND m.departed IS NULL AND m.role='partner'
    JOIN households h ON h.id=m.household AND h.dissolved IS NULL
    WHERE p.home=? AND p.id<>? AND p.death IS NULL AND ?-p.birth BETWEEN 21 AND 67
      AND (SELECT count(*) FROM household_members t WHERE t.household=h.id AND t.departed IS NULL
           AND t.role='child')<7
    GROUP BY p.id,m.household
    ORDER BY m.household=? DESC,min(k.priority),h.savings DESC,p.loyalty DESC,p.id LIMIT 1''',
                      (mother, father, mother, father, mother, father, mother, father, sid, child, year, sibling_home or -1)).fetchone()


def find_foster(db, year, sid, child):
    """Find foster.

    Parameters: db, year, sid, child.
    """
    return db.execute('''SELECT
        p.id,
        h.id,
        4
    FROM households h JOIN people p ON p.id=h.steward
        WHERE h.home=? AND h.dissolved IS NULL AND p.death IS NULL AND p.id<>?
          AND h.savings>=12 AND p.loyalty>=74 AND ?-p.birth BETWEEN 24 AND 62
          AND (SELECT count(*) FROM household_members m WHERE m.household=h.id
               AND m.departed IS NULL AND m.role='child')<4
        ORDER BY h.savings DESC,p.loyalty DESC,p.id LIMIT 1''', (sid, child, year)).fetchone()


def assign(db, year, pid, sid, original, guardian, new_home, kind):
    """Assign.

    Parameters: db, year, pid, sid, original, guardian, new_home, kind.
    """
    db.execute('UPDATE care_placements SET ended=? WHERE person=? AND ended IS NULL', (year, pid))
    db.execute('''INSERT INTO care_placements(person,guardian,household,settlement,previous_household,began,reason)
        VALUES(?,?,?,?,?,?,?)''', (pid, guardian, new_home, sid, original, year, kind))
    if new_home is not None and new_home != original:
        db.execute('UPDATE household_members SET departed=? WHERE person=? AND departed IS NULL', (year, pid))
        db.execute('''INSERT INTO household_members VALUES(?,?,'child',?,NULL)
            ON CONFLICT(household,person) DO UPDATE SET departed=NULL''', (new_home, pid, year))
        if original is not None:
            settle_household(db, year, original)
    if guardian is not None:
        record(db, year, 'child_placed', pid,
               f'Placed with guardian #{guardian} in household #{new_home} ({kind})')
    else:
        record(db, year, 'public_care', pid, f'Placed under settlement #{sid} care')


def place(db, year):
    """Place.

    Parameters: db, year.
    """
    siblings = {}
    for pid, sid, mother, father, old in pending(db, year):
        key = (mother, father)
        available = guardian_for(db, year, pid, sid, mother, father, siblings.get(key))
        if available is None:
            available = find_foster(db, year, sid, pid)
        if available:
            guardian, home, rank = available
            siblings[key] = home
            assign(db, year, pid, sid, old, guardian, home, 'kinship' if rank <= 3 else 'foster')
        elif not db.execute('SELECT 1 FROM care_placements WHERE person=? AND ended IS NULL', (pid,)).fetchone():
            assign(db, year, pid, sid, old, None, None, 'public')


def support(db, year):
    """Support.

    Parameters: db, year.
    """
    db.execute('''UPDATE care_placements SET settlement=p.home FROM people p
        WHERE care_placements.person=p.id AND care_placements.ended IS NULL
          AND care_placements.guardian IS NULL AND p.home IS NOT NULL AND p.home<>care_placements.settlement''')
    for sid, total, treasury in db.execute('''SELECT c.settlement,count(*),e.treasury FROM care_placements c
        JOIN settlement_economy e ON e.settlement=c.settlement
        WHERE c.ended IS NULL AND c.guardian IS NULL GROUP BY c.settlement''').fetchall():
        stipend = min(total, treasury // 10)
        db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (stipend, sid))
        db.execute('INSERT INTO public_care VALUES(?,?,?,?)', (sid, year, total, stipend))


def review_adoptions(db, year, seed=0):
    """Offer durable legal adoption only after documented care and assent.

    Adoption is a legal/social relation, not a rewrite of mother/father fields.
    A declined or under-resourced offer remains historical evidence rather than
    being retried invisibly every year.
    """
    from mandate_sim.society.society import rng_for

    rows = db.execute(
        '''SELECT c.id,c.person,c.guardian,c.household,c.began,p.birth,h.savings
           FROM care_placements c JOIN people p ON p.id=c.person
           JOIN people g ON g.id=c.guardian JOIN households h ON h.id=c.household
           WHERE c.ended IS NULL AND c.reason IN ('kinship','foster')
             AND c.guardian IS NOT NULL AND c.household IS NOT NULL
             AND p.death IS NULL AND g.death IS NULL AND ?-c.began>=4
             AND ?-p.birth BETWEEN 7 AND 17
             AND NOT EXISTS(SELECT 1 FROM adoption_records a WHERE a.placement=c.id)
           ORDER BY c.id LIMIT 24''', (year, year),
    ).fetchall()
    for placement, child, guardian, household, began, birth, savings in rows:
        child_assent = int(rng_for(seed, 'adoption-assent', child, guardian, year).randrange(100) < 68)
        guardian_consent = int(rng_for(seed, 'adoption-consent', guardian, child, year).randrange(100) < 74)
        status = 'completed' if child_assent and guardian_consent and savings >= 18 else (
            'deferred' if child_assent and guardian_consent else 'declined'
        )
        db.execute('''INSERT INTO adoption_records
                      (child,guardian,household,placement,year,child_assent,guardian_consent,status)
                      VALUES(?,?,?,?,?,?,?,?)''',
                   (child, guardian, household, placement, year, child_assent, guardian_consent, status))
        if status == 'completed':
            db.execute("UPDATE care_placements SET reason='adoption' WHERE id=?", (placement,))
            record(db, year, 'legal_adoption', child,
                   f'Entered legal family of guardian #{guardian} after care placement #{placement}')


def step(db, year, seed=0):
    """Step.

    Parameters: db, year.
    """
    close_invalid(db, year)
    place(db, year)
    support(db, year)
    review_adoptions(db, year, seed)


def inspect(db, pid):
    """Inspect.

    Parameters: db, pid.
    """
    for guardian, home, sid, year, ended, reason in db.execute('''SELECT
        guardian,
        household,
        settlement,
        began,
        ended,
        reason
    FROM care_placements WHERE person=? ORDER BY began DESC,id DESC LIMIT 15''', (pid,)):
        location = f'guardian #{guardian}, household #{home}' if guardian else f'public care in settlement #{sid}'
        print(f'{location} | {reason} since {year}' +
              (f' until {ended}' if ended is not None else ''))


def inspect_settlement(db, sid, page=1):
    """Inspect settlement.

    Parameters: db, sid, page.
    """
    if page < 1 or page > 1000000:
        raise ValueError('Page out of range')
    town = db.execute('SELECT name FROM settlements WHERE id=?', (sid,)).fetchone()
    if not town:
        print('No such settlement.')
        return
    year = int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
    active = db.execute('''SELECT count(*) FROM care_placements
        WHERE settlement=? AND guardian IS NULL AND ended IS NULL''', (sid,)).fetchone()[0]
    print(f'Public care in {town[0]} (settlement #{sid}) | {active} active dependents')
    dependents = db.execute('''SELECT
        p.id,
        p.name,
        p.birth,
        c.began,
        c.reason
    FROM care_placements c JOIN people p ON p.id=c.person
        WHERE c.settlement=? AND c.guardian IS NULL AND c.ended IS NULL
        ORDER BY c.began,p.id LIMIT 15 OFFSET ?''', (sid, (page - 1) * 15)).fetchall()
    if not dependents:
        print('  No active dependents on this page.')
    for pid, name, birth, began, reason in dependents:
        print(f'  #{pid} {name} | age {max(0,year-birth)}'
              f' | under public care since {began} ({reason})')
    history = db.execute('''SELECT
        year,
        dependents,
        stipend
    FROM public_care
        WHERE settlement=? ORDER BY year DESC LIMIT 15 OFFSET ?''', (sid, (page - 1) * 15)).fetchall()
    if not history:
        print('  No annual public-care records on this page.')
    for year, count, stipend in history:
        print(f'  Year {year} | {count} dependents | stipend {stipend}')
