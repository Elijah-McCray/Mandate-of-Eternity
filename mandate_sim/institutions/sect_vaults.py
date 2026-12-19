"""Restricted copies that preserve sect teachings across generations."""

from mandate_sim.world.civilization import record
from mandate_sim.institutions.sect_finance import post
from mandate_sim.economy.workshops import adjust
from mandate_sim.economy import labor_capacity
from mandate_sim.runtime import tasks
from mandate_sim.cultivation import manuscript_studies, manuscript_writing


SCHEMA = """
CREATE TABLE sect_vault_copies(
    id INTEGER PRIMARY KEY, sect INTEGER NOT NULL REFERENCES organizations(id),
    technique INTEGER NOT NULL REFERENCES techniques(id), source INTEGER NOT NULL REFERENCES manuscripts(id),
    custodian INTEGER NOT NULL REFERENCES people(id), copied INTEGER NOT NULL,
    condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100), retired INTEGER
);
CREATE UNIQUE INDEX active_vault_copy ON sect_vault_copies(sect,technique) WHERE retired IS NULL;
CREATE INDEX vault_technique_survival ON sect_vault_copies(technique,sect) WHERE retired IS NULL;
CREATE TABLE sect_vault_service(
    copy INTEGER NOT NULL REFERENCES sect_vault_copies(id), year INTEGER NOT NULL,
    paper INTEGER NOT NULL CHECK(paper>0), funds INTEGER NOT NULL CHECK(funds>0),
    purpose TEXT NOT NULL CHECK(purpose IN ('copy','restoration')),
    PRIMARY KEY(copy,year)
);
CREATE TABLE sect_vault_studies(
    copy INTEGER NOT NULL REFERENCES sect_vault_copies(id),
    person INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    condition_before INTEGER NOT NULL CHECK(condition_before BETWEEN 0 AND 100),
    PRIMARY KEY(copy,person), UNIQUE(person,year)
);
"""

ACCESS_SCHEMA = """
CREATE TABLE sect_vault_access_evidence(
    copy INTEGER NOT NULL REFERENCES sect_vault_copies(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    technique INTEGER NOT NULL REFERENCES techniques(id),
    access TEXT NOT NULL CHECK(access='restricted sect vault'),
    source_manuscript INTEGER NOT NULL REFERENCES manuscripts(id),
    age INTEGER NOT NULL,
    loyalty INTEGER NOT NULL,
    membership_since INTEGER NOT NULL,
    comprehension INTEGER NOT NULL,
    literacy INTEGER NOT NULL,
    required_difficulty INTEGER NOT NULL,
    affinity INTEGER NOT NULL,
    root INTEGER NOT NULL,
    physique INTEGER NOT NULL,
    condition_before INTEGER NOT NULL CHECK(condition_before BETWEEN 0 AND 100),
    PRIMARY KEY(copy,person,year)
);
CREATE INDEX sect_vault_access_person ON sect_vault_access_evidence(person,year DESC,copy);
"""


EDITION_SCHEMA = """
CREATE TABLE vault_edition_sources(
    copy INTEGER PRIMARY KEY REFERENCES sect_vault_copies(id),
    edition INTEGER NOT NULL REFERENCES manuscript_editions(id),
    event INTEGER NOT NULL UNIQUE REFERENCES events(id)
);
"""

READABLE = 20


def keeper_available(db, year, home, leader):
    """Keeper available.

    Parameters: db, year, home, leader.
    """
    return not tasks.obstacle(db, leader, home) and bool(
        labor_capacity.service_slots(db, year, [leader], 'archive services', 4))


def fund(db, sect, home, year, paper, funds, purpose, sponsor):
    """Fund.

    Parameters: db, sect, home, year, paper, funds, purpose, sponsor.
    """
    balance = db.execute('SELECT balance FROM sect_endowments WHERE sect=?', (sect,)).fetchone()
    if balance is None or balance[0] < funds + 3 or not adjust(db, home, 'paper', -paper):
        return False
    if not post(db, sect, year, purpose, -funds, sponsor):
        raise RuntimeError(f'Sect #{sect} could not pay for vault work')
    return True


def copies(db, year):
    """Copies.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT
        o.id,
        o.home,
        o.leader,
        m.id,
        m.technique
    FROM organizations o
        JOIN sect_charters c ON c.organization=o.id
        JOIN people leader ON leader.id=o.leader
        JOIN settlements s ON s.id=o.home
        JOIN manuscripts m ON m.organization=o.id
        JOIN techniques t ON t.id=m.technique
        WHERE o.kind='sect' AND o.dissolved IS NULL AND leader.death IS NULL AND leader.home=o.home
          AND c.doctrine IN ('archives','seclusion') AND s.shortage=0
          AND m.expires>=? AND t.lost_year IS NULL AND (o.id+?)%3=0
          AND (SELECT count(*) FROM sect_vault_copies v WHERE v.sect=o.id AND v.retired IS NULL)<4
          AND NOT EXISTS (SELECT 1 FROM sect_vault_copies v WHERE v.sect=o.id
             AND v.technique=m.technique AND v.retired IS NULL)
        ORDER BY o.id,m.expires,t.difficulty DESC,m.id''', (year, year)).fetchall()
    sponsored = set()
    for sect, home, leader, manuscript, technique in candidates:
        if sect in sponsored or not manuscript_studies.available(db, manuscript):
            continue
        if not keeper_available(db, year, home, leader) or not fund(db, sect, home, year, 3, 8, 'vault_copy', leader):
            continue
        sponsored.add(sect)
        identity = db.execute('''INSERT INTO sect_vault_copies(sect,technique,source,custodian,copied,condition)
            VALUES(?,?,?,?,?,90)''', (sect, technique, manuscript, leader, year)).lastrowid
        db.execute("INSERT INTO sect_vault_service VALUES(?,?,3,8,'copy')", (identity, year))
        labor_capacity.record_service(
            db, year, leader, 'archive services', 'vault copying', identity)
        edition = manuscript_writing.preserve_edition(db, manuscript, 'observed at vault deposit')
        event = record(db, year, 'sect_vault_copied', leader,
                       f'Sect #{sect} deposited technique #{technique} as restricted copy #{identity}')
        db.execute('INSERT INTO vault_edition_sources VALUES(?,?,?)', (identity, edition, event))


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        v.id,
        v.sect,
        v.condition,
        v.custodian,
        o.home,
        o.leader,
        o.dissolved,
        s.shortage,
        p.death
    FROM sect_vault_copies v JOIN organizations o ON o.id=v.sect
        JOIN settlements s ON s.id=o.home LEFT JOIN people p ON p.id=o.leader
        WHERE v.retired IS NULL AND v.copied<? ORDER BY v.id''', (year,)).fetchall()
    for identity, sect, condition, custodian, home, leader, dissolved, shortage, death in rows:
        state = max(0, condition - 3 - int(shortage > 0))
        has_leader = leader is not None and death is None
        if dissolved is None and has_leader:
            custodian = leader
            if (state < 50 and not shortage and (identity + year) % 3 == 0 and
                    keeper_available(db, year, home, leader) and
                    fund(db, sect, home, year, 2, 5, 'vault_restoration', leader)):
                labor_capacity.record_service(
                    db, year, leader, 'archive services', 'vault restoration', identity)
                state = min(100, state + 32)
                db.execute("INSERT INTO sect_vault_service VALUES(?,?,2,5,'restoration')",
                           (identity, year))
        retired = year if state == 0 or dissolved is not None else None
        db.execute('UPDATE sect_vault_copies SET condition=?,custodian=?,retired=? WHERE id=?',
                   (state, custodian, retired, identity))
        if retired is not None:
            record(db, year, 'sect_vault_closed', custodian,
                   f'Sect #{sect} lost access to restricted copy #{identity}')


def learners(db, year, sect, home, technique, identity):
    """Learners.

    Parameters: db, year, sect, home, technique, identity.
    """
    return db.execute('''SELECT p.id,p.root,p.physique,p.comprehension,coalesce(a.literacy,0),
            p.birth,p.loyalty,m.joined
        FROM memberships m JOIN people p ON p.id=m.person
        LEFT JOIN academic_profiles a ON a.person=p.id
        WHERE m.organization=? AND m.joined<=?-2 AND p.home=? AND p.death IS NULL
          AND ?-p.birth>=18 AND (p.root>0 OR p.physique>0) AND p.loyalty>=55
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.technique=?)
          AND NOT EXISTS (SELECT 1 FROM sect_vault_studies r WHERE r.person=p.id AND (r.year=? OR r.copy=?))
        ORDER BY p.loyalty DESC,p.comprehension DESC,p.id LIMIT 16''',
                      (sect, year, home, year, technique, year, identity)).fetchall()


def study(db, year):
    """Study.

    Parameters: db, year.
    """
    from mandate_sim.cultivation.cultivation import compatible, learn

    rows = db.execute('''SELECT
        v.id,
        v.sect,
        v.technique,
        v.condition,
        o.home,
        t.affinity,
        t.difficulty
    FROM sect_vault_copies v JOIN organizations o ON o.id=v.sect JOIN techniques t ON t.id=v.technique
        JOIN settlements s ON s.id=o.home
        WHERE v.copied<? AND v.retired IS NULL AND v.condition>=? AND t.lost_year IS NULL
          AND o.dissolved IS NULL AND s.shortage=0 AND (v.id+?)%3=0
          AND NOT EXISTS (SELECT 1 FROM memberships m JOIN people p ON p.id=m.person
              JOIN knowledge k ON k.person=p.id AND k.technique=v.technique
              WHERE m.organization=v.sect AND p.death IS NULL AND p.home=o.home)
        ORDER BY v.sect,v.id''', (year, READABLE, year)).fetchall()
    for identity, sect, technique, state, home, affinity, difficulty in rows:
        keeper = db.execute('SELECT custodian FROM sect_vault_copies WHERE id=?',
                            (identity,)).fetchone()[0]
        if not keeper_available(db, year, home, keeper):
            continue
        for pid, root, physique, comprehension, literacy, birth, loyalty, joined in learners(
                db, year, sect, home, technique, identity):
            if not compatible(root, physique, affinity) or (2 * comprehension + literacy) // 3 < difficulty:
                continue
            if pid == keeper or tasks.obstacle(db, pid, home) or not labor_capacity.service_slots(
                    db, year, [pid], 'restricted reading', 4):
                continue
            if not learn(db, year, pid, technique, mastery=12 + literacy // 12,
                         source_type='sect vault', source_id=identity):
                continue
            labor_capacity.record_service(
                db, year, keeper, 'archive services', 'vault admission', identity)
            labor_capacity.record_service(
                db, year, pid, 'restricted reading', 'vault study', identity)
            db.execute('INSERT INTO sect_vault_studies VALUES(?,?,?,?)',
                       (identity, pid, year, state))
            source = db.execute('SELECT source FROM sect_vault_copies WHERE id=?',
                                (identity,)).fetchone()[0]
            db.execute('''INSERT INTO sect_vault_access_evidence
                (copy,person,year,technique,access,source_manuscript,age,loyalty,membership_since,
                 comprehension,literacy,required_difficulty,affinity,root,physique,condition_before)
                VALUES(?,?,?,?,'restricted sect vault',?,?,?,?,?,?,?,?,?,?,?)''',
                       (identity, pid, year, technique, source, year - birth, loyalty, joined, comprehension,
                        literacy, difficulty, affinity, root, physique, state))
            db.execute('UPDATE sect_vault_copies SET condition=condition-4 WHERE id=?', (identity,))
            record(db, year, 'sect_vault_transmission', pid,
                   f'Learned technique #{technique} from restricted copy #{identity} of sect #{sect}')
            break


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    maintain(db, year)
    study(db, year)
    copies(db, year)


def inspect(db, sect):
    """Inspect.

    Parameters: db, sect.
    """
    for identity, name, technique, source, copied, custodian, condition, retired in db.execute('''SELECT
        v.id,
        t.name,
        v.technique,
        v.source,
        v.copied,
        v.custodian,
        v.condition,
        v.retired
    FROM sect_vault_copies v JOIN techniques t ON t.id=v.technique
        WHERE v.sect=? ORDER BY v.copied DESC,v.id DESC LIMIT 20''', (sect,)):
        status = f'retired in {retired}' if retired is not None else f'condition {condition}/100'
        print(f'Copy #{identity} | {name} (#{technique}) from manuscript #{source} | deposited {copied} '
              f'| custodian #{custodian} | {status}')
        origin = db.execute(
            'SELECT edition,event FROM vault_edition_sources WHERE copy=?', (identity,)).fetchone()
        if origin:
            print(f'  Source edition #{origin[0]} | deposit event #{origin[1]}')
    for year, person, identity in db.execute('''SELECT
        a.year,
        a.person,
        a.copy
    FROM sect_vault_studies a
        JOIN sect_vault_copies v ON v.id=a.copy WHERE v.sect=? ORDER BY a.year DESC,a.person LIMIT 20''', (sect,)):
        print(f'Year {year} | person #{person} learned from copy #{identity}')
    for identity, person, year, age, loyalty, joined, comprehension, literacy, difficulty, affinity, condition in db.execute('''SELECT
        copy,
        person,
        year,
        age,
        loyalty,
        membership_since,
        comprehension,
        literacy,
        required_difficulty,
        affinity,
        condition_before
    FROM sect_vault_access_evidence WHERE copy IN
            (SELECT id FROM sect_vault_copies WHERE sect=?) ORDER BY year DESC,copy,person LIMIT 20''',
                                                                                                                             (sect,)):
        print(f'Access basis: year {year} | copy #{identity} | student #{person} | age {age} '
              f'| loyalty {loyalty} | member since {joined} | comprehension {comprehension}, literacy {literacy} '
              f'| difficulty {difficulty}, affinity {affinity}, copy condition {condition}')
    for identity, studies in db.execute('''SELECT s.copy,count(*) FROM sect_vault_studies s
        JOIN sect_vault_copies v ON v.id=s.copy
        WHERE v.sect=? AND NOT EXISTS(SELECT 1 FROM sect_vault_access_evidence x
            WHERE x.copy=s.copy AND x.person=s.person AND x.year=s.year)
        GROUP BY s.copy ORDER BY s.copy LIMIT 20''', (sect,)):
        print(f'Copy #{identity}: admission basis not retained for {studies} older studies.')
