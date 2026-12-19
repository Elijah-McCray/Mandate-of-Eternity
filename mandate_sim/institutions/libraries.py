"""Public archives, consented manuscript copies, and study access."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.cultivation import compatible, learn
from mandate_sim.institutions import archive_couriers
from mandate_sim.institutions import written_languages
from mandate_sim.institutions import calligraphy
from mandate_sim.institutions import scripture
from mandate_sim.institutions import replication_reports


SCHEMA = """
CREATE TABLE libraries(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    school INTEGER NOT NULL REFERENCES schools(id), archivist INTEGER NOT NULL REFERENCES people(id),
    opened INTEGER NOT NULL, closed INTEGER
);
CREATE UNIQUE INDEX town_public_archive ON libraries(settlement) WHERE closed IS NULL;
CREATE TABLE folios(
    id INTEGER PRIMARY KEY, library INTEGER NOT NULL REFERENCES libraries(id),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    source_manuscript INTEGER REFERENCES manuscripts(id), parent_folio INTEGER REFERENCES folios(id),
    copied INTEGER NOT NULL, expires INTEGER NOT NULL, condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    CHECK(source_manuscript IS NOT NULL OR parent_folio IS NOT NULL)
);
CREATE INDEX folios_by_method ON folios(technique,expires);
CREATE INDEX library_inventory ON folios(library,technique,expires);
CREATE TABLE archive_visits(
    library INTEGER NOT NULL REFERENCES libraries(id), person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, folio INTEGER NOT NULL REFERENCES folios(id), discovered INTEGER NOT NULL,
    PRIMARY KEY(library,person,year)
);
CREATE TABLE archive_copy_agreements(
    id INTEGER PRIMARY KEY, source INTEGER NOT NULL REFERENCES libraries(id),
    destination INTEGER NOT NULL REFERENCES libraries(id), folio INTEGER NOT NULL REFERENCES folios(id),
    signed INTEGER NOT NULL, delivered INTEGER, fee INTEGER NOT NULL CHECK(fee>=0),
    CHECK(source<>destination)
);
CREATE UNIQUE INDEX pending_archive_exchange ON archive_copy_agreements(destination,folio) WHERE delivered IS NULL;
"""

ACCESS_SCHEMA = """
CREATE TABLE archive_access_evidence(
    library INTEGER NOT NULL REFERENCES libraries(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    folio INTEGER NOT NULL REFERENCES folios(id),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    access TEXT NOT NULL CHECK(access='public archive'),
    root INTEGER NOT NULL,
    physique INTEGER NOT NULL,
    comprehension INTEGER NOT NULL,
    literacy INTEGER NOT NULL,
    difficulty INTEGER NOT NULL,
    affinity INTEGER NOT NULL,
    condition_before INTEGER NOT NULL CHECK(condition_before BETWEEN 0 AND 100),
    source_manuscript INTEGER REFERENCES manuscripts(id),
    parent_folio INTEGER REFERENCES folios(id),
    PRIMARY KEY(library,person,year)
);
CREATE INDEX archive_access_person ON archive_access_evidence(person,year DESC,library);
"""


def open_archives(db, year):
    """Open archives.

    Parameters: db, year.
    """
    for school, home, archivist, population in db.execute('''SELECT
        k.id,
        k.settlement,
        k.head,
        s.population
    FROM schools k JOIN settlements s ON s.id=k.settlement JOIN people p ON p.id=k.head
        WHERE k.closed IS NULL AND p.death IS NULL AND s.shortage=0 AND s.population>=110
         AND (k.id+?)%5=0 AND NOT EXISTS (
             SELECT 1 FROM libraries a WHERE a.settlement=k.settlement AND a.closed IS NULL)
        ORDER BY k.id''', (year,)).fetchall():
        cash = max(8, population // 100)
        if not db.execute('''UPDATE settlement_economy SET treasury=treasury-?
            WHERE settlement=? AND treasury>=?''', (cash, home, cash)).rowcount:
            continue
        identity = db.execute('''INSERT INTO libraries(settlement,school,archivist,opened)
            VALUES(?,?,?,?)''', (home, school, archivist, year)).lastrowid
        record(db, year, 'library_opened', archivist,
               f'Opened public archive #{identity} in settlement #{home}')


def keepers(db, year):
    """Keepers.

    Parameters: db, year.
    """
    from mandate_sim.institutions import archive_work

    for library, school, old, status, head in db.execute('''SELECT
        a.id,
        a.school,
        a.archivist,
        k.closed,
        k.head
    FROM libraries a JOIN schools k ON k.id=a.school
        WHERE a.closed IS NULL AND (k.closed IS NOT NULL OR a.archivist<>k.head) ORDER BY a.id''').fetchall():
        if status is not None:
            archive_work.interrupt_library(
                db, library, year, 'public archive closed with its school')
            db.execute('UPDATE libraries SET closed=? WHERE id=?', (year, library))
            record(db, year, 'library_closed', old, f'Public archive #{library} closed')
        else:
            archive_work.interrupt_library(db, library, year, 'archive stewardship changed')
            db.execute('UPDATE libraries SET archivist=? WHERE id=?', (head, library))
            record(db, year, 'archivist_changed', head, f'Became archivist of library #{library}')


def copy_local(db, year):
    """Copy local.

    Parameters: db, year.
    """
    from mandate_sim.institutions import archive_work

    chosen = db.execute('''SELECT
        a.id,
        a.settlement,
        a.archivist,
        o.id,
        m.id,
        m.technique,
        m.author
    FROM libraries a JOIN organizations o ON o.home=a.settlement
        JOIN manuscripts m ON m.organization=o.id JOIN sect_charters c ON c.organization=o.id
        JOIN people p ON p.id=m.author JOIN techniques t ON t.id=m.technique
        WHERE a.closed IS NULL AND a.opened<? AND m.expires>=? AND o.dissolved IS NULL
          AND p.death IS NULL AND p.loyalty>=50 AND c.doctrine IN ('archives','outreach')
          AND t.lost_year IS NULL AND (a.id+?)%3=0
          AND NOT EXISTS (SELECT 1 FROM folios f WHERE f.library=a.id AND f.technique=m.technique
              AND f.expires>=? AND f.condition>0)
        ORDER BY a.id,m.written DESC,m.id''', (year, year, year, year + 8)).fetchall()
    copied = set()
    for library, home, archivist, organization, manuscript, technique, author in chosen:
        if library in copied:
            continue
        if archive_work.commission(db, year, library, home, archivist, organization,
                                   manuscript, technique, author):
            copied.add(library)


def circulation(db, year):
    """Circulation.

    Parameters: db, year.
    """
    libraries = db.execute('''SELECT
        a.id,
        a.settlement
    FROM libraries a JOIN settlements s ON s.id=a.settlement
        WHERE a.closed IS NULL AND s.shortage=0 AND (a.id+?)%2=0 ORDER BY a.id''', (year,)).fetchall()
    for identity, home in libraries:
        stock = db.execute('''SELECT
            f.id,
            f.technique,
            t.affinity,
            t.difficulty,
            f.condition,
            f.source_manuscript,
            f.parent_folio
        FROM shelved_folios f
            JOIN techniques t ON t.id=f.technique
            WHERE f.library=? AND f.expires>=? AND f.condition>=15 AND t.lost_year IS NULL
            ORDER BY f.copied DESC,f.id LIMIT 10''', (identity, year)).fetchall()
        if not stock:
            continue
        condition = {folio: state for folio, _, _, _, state, _, _ in stock}
        sources = {folio: (manuscript, parent) for folio, _, _, _, _, manuscript, parent in stock}
        readers = db.execute('''SELECT p.id,p.root,p.physique,p.comprehension,coalesce(a.literacy,0)
            FROM people p LEFT JOIN academic_profiles a ON a.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=16 AND (p.root>0 OR p.physique>0)
              AND (p.comprehension>=70 OR a.literacy>=48)
              AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
            ORDER BY (p.id*4177+?*8191)%100003,p.id LIMIT 10''', (home, year, year)).fetchall()
        for pid, root, physique, skill, literacy in readers:
            for folio, technique, affinity, difficulty, _, _, _ in stock:
                if condition[folio] < 15 or not compatible(root, physique, affinity) or skill // 2 + literacy // 2 < difficulty:
                    continue
                readable, translation = written_languages.access(db, pid, folio, home, year)
                if not readable:
                    continue
                known = db.execute(
                    'SELECT 1 FROM knowledge WHERE person=? AND technique=?', (pid, technique)).fetchone()
                if known and not replication_reports.unread(db, folio, pid, year):
                    continue
                annotation, clarity = scripture.bonus(db, folio, year)
                from mandate_sim.institutions import archive_bookings
                booking = archive_bookings.request(db, identity, pid, folio, 'reading', year, year)
                if not archive_bookings.admit(db, booking, year):
                    archive_bookings.close(db, booking, year, 'cancelled', 'no desk available')
                    continue
                booked = db.execute(
                    'SELECT folio FROM archive_bookings WHERE id=?', (booking,)).fetchone()
                if booked != (folio,):
                    archive_bookings.close(db, booking, year, 'cancelled', 'reserved folio changed')
                    continue
                learned = learn(db, year, pid, technique, mastery=16 +
                                literacy // 15 + clarity, folio=folio)
                reports = replication_reports.read(db, booking, folio, pid, year)
                if learned or reports:
                    reason = 'study completed' if learned else 'replication report read'
                    archive_bookings.close(db, booking, year, 'fulfilled', reason)
                    if learned and annotation is not None:
                        db.execute('INSERT INTO annotation_readings VALUES(?,?,?,?)',
                                   (annotation, pid, year, clarity))
                    if learned and translation is not None:
                        db.execute('INSERT INTO translation_readings VALUES(?,?,?)',
                                   (translation, pid, year))
                    db.execute('INSERT INTO archive_visits VALUES(?,?,?,?,?)',
                               (identity, pid, year, folio, int(learned)))
                    if learned:
                        db.execute('''INSERT INTO archive_access_evidence
                        (library,person,year,folio,technique,access,root,physique,comprehension,
                         literacy,difficulty,affinity,condition_before,source_manuscript,parent_folio)
                        VALUES(?,?,?,?,?,'public archive',?,?,?,?,?,?,?,?,?)''',
                                   (identity, pid, year, folio, technique, root, physique, skill, literacy,
                                    difficulty, affinity, condition[folio], *sources[folio]))
                    condition[folio] -= 2
                    db.execute('UPDATE folios SET condition=? WHERE id=?',
                               (condition[folio], folio))
                    record(db, year, 'public_folio_read', pid,
                           f'Read folio #{folio} of technique #{technique} in archive #{identity}')
                    break
                archive_bookings.close(db, booking, year, 'cancelled', 'already known')


def arrange(db, year):
    """Arrange.

    Parameters: db, year.
    """
    archives = db.execute('''SELECT
        id,
        settlement
    FROM libraries WHERE closed IS NULL
        ORDER BY settlement,id''').fetchall()
    links = archive_couriers.network(db, year)
    for source, from_home in archives:
        if (source + year) % 5:
            continue
        for destination, home in archives:
            if source == destination:
                continue
            path = archive_couriers.route(links, from_home, home)
            if path is None:
                continue
            fee = 4 * (len(path) - 1)
            available = db.execute('''SELECT f.id FROM shelved_folios f WHERE f.library=? AND f.expires>=?
                AND f.condition>=32
                AND NOT EXISTS (SELECT 1 FROM archive_bookings b WHERE b.folio=f.id AND b.closed IS NULL)
                AND NOT EXISTS (SELECT 1 FROM folios copy WHERE copy.library=? AND copy.technique=f.technique
                    AND copy.expires>=? AND copy.condition>=10)
                AND NOT EXISTS (SELECT 1 FROM archive_copy_agreements p WHERE p.destination=? AND p.folio=f.id
                    AND p.delivered IS NULL) ORDER BY f.condition DESC,f.id LIMIT 1''',
                                   (source, year + len(path) - 1, destination, year, destination)).fetchone()
            if available is None:
                continue
            paid = db.execute('''UPDATE settlement_economy SET treasury=treasury-?
                WHERE settlement=? AND treasury>=?''', (fee, home, fee)).rowcount
            if not paid:
                continue
            agreement = db.execute('''INSERT INTO archive_copy_agreements(source,destination,folio,signed,fee)
                VALUES(?,?,?,?,?)''', (source, destination, available[0], year, fee)).lastrowid
            archive_couriers.schedule(db, agreement, path, year)


def receive(db, year):
    """Receive.

    Parameters: db, year.
    """
    archive_couriers.advance(db, year)
    for pact, source, target, from_home, home, archivist, status_a, status_b, folio, technique, expires, fee in db.execute('''SELECT
        x.id,
        x.source,
        x.destination,
        a.settlement,
        b.settlement,
        b.archivist,
        a.closed,
        b.closed,
        f.id,
        f.technique,
        f.expires,
        x.fee
    FROM archive_copy_agreements x JOIN libraries a ON a.id=x.source
        JOIN libraries b ON b.id=x.destination JOIN folios f ON f.id=x.folio
        WHERE x.delivered IS NULL AND x.signed<?
          AND NOT EXISTS(SELECT 1 FROM archive_route_plans p WHERE p.agreement=x.id)
        ORDER BY x.id''', (year,)).fetchall():
        connected = db.execute('''SELECT 1 FROM roads WHERE first=? AND second=? AND blocked_until<?''',
                               (*sorted((from_home, home)), year)).fetchone()
        accessible = db.execute('''SELECT 1 FROM folios f WHERE f.id=? AND f.condition>=15
            AND NOT EXISTS(SELECT 1 FROM folio_loans b WHERE b.folio=f.id AND b.closed IS NULL)''',
                                (folio,)).fetchone()
        reason = 'archive, source or road unavailable'
        if status_a is None and status_b is None and expires >= year and connected and accessible:
            reason = archive_couriers.receive_copy(
                db, year, pact, target, home, from_home, fee, folio, technique, 1)
        if reason:
            archive_couriers._fail(db, year, pact, home, fee, reason)


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    from mandate_sim.institutions import archive_loans, archive_bookings, archive_work, archive_storage

    archive_loans.return_due(db, year)
    archive_bookings.sweep(db, year)
    archive_work.reconcile_sources(db, year)
    keepers(db, year)
    open_archives(db, year)
    receive(db, year)
    copy_local(db, year)
    written_languages.prepare(db, year)
    calligraphy.step(db, year)
    scripture.step(db, year)
    archive_loans.lend(db, year)
    circulation(db, year)
    arrange(db, year)
    archive_storage.settle(db, year)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for archive, person, opened, closed in db.execute('''SELECT
        id,
        archivist,
        opened,
        closed
    FROM libraries
        WHERE settlement=? ORDER BY opened DESC,id DESC LIMIT 12''', (sid,)):
        print(f'Library #{archive} | archivist #{person} | opened {opened}' +
              (f' | closed {closed}' if closed is not None else ''))
        for folio, technique, copied, expires, state in db.execute('''SELECT
            id,
            technique,
            copied,
            expires,
            condition
        FROM folios WHERE library=? ORDER BY copied DESC,id DESC LIMIT 25''', (archive,)):
            print(
                f'  Folio #{folio} | technique #{technique} | copied {copied} | usable through {expires} | condition {state}')
            for person, year, root, physique, comprehension, literacy, difficulty, affinity, before in db.execute('''SELECT
                person,
                year,
                root,
                physique,
                comprehension,
                literacy,
                difficulty,
                affinity,
                condition_before
            FROM archive_access_evidence WHERE library=? AND folio=? ORDER BY year DESC,person LIMIT 5''',
                                                                                                                  (archive, folio)):
                print(f'    Reader #{person} in {year} | public access | roots {root}/{physique}, '
                      f'comprehension {comprehension}, literacy {literacy} | difficulty {difficulty}, '
                      f'affinity {affinity}, condition before {before}')
            legacy = db.execute('''SELECT count(*) FROM archive_visits v WHERE v.library=? AND v.folio=?
                AND NOT EXISTS(SELECT 1 FROM archive_access_evidence x WHERE x.library=v.library
                    AND x.person=v.person AND x.year=v.year AND x.folio=v.folio)''',
                                (archive, folio)).fetchone()[0]
            if legacy:
                print(f'    Admission basis not retained for {legacy} older readers.')
    archive_couriers.inspect(db, sid)
