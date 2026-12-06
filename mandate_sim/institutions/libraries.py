"""Public archives, consented manuscript copies, and study access."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.cultivation import compatible, learn
from mandate_sim.economy.workshops import adjust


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


def open_archives(db, year):
    for school,home,archivist,population in db.execute('''SELECT k.id,k.settlement,k.head,s.population
        FROM schools k JOIN settlements s ON s.id=k.settlement JOIN people p ON p.id=k.head
        WHERE k.closed IS NULL AND p.death IS NULL AND s.shortage=0 AND s.population>=110
         AND (k.id+?)%5=0 AND NOT EXISTS (
             SELECT 1 FROM libraries a WHERE a.settlement=k.settlement AND a.closed IS NULL)
        ORDER BY k.id''',(year,)).fetchall():
        cash=max(8,population//100)
        if not db.execute('''UPDATE settlement_economy SET treasury=treasury-?
            WHERE settlement=? AND treasury>=?''',(cash,home,cash)).rowcount:
            continue
        identity=db.execute('''INSERT INTO libraries(settlement,school,archivist,opened)
            VALUES(?,?,?,?)''',(home,school,archivist,year)).lastrowid
        record(db,year,'library_opened',archivist,f'Opened public archive #{identity} in settlement #{home}')


def keepers(db, year):
    for library,school,old,status,head in db.execute('''SELECT a.id,a.school,a.archivist,k.closed,k.head
        FROM libraries a JOIN schools k ON k.id=a.school
        WHERE a.closed IS NULL AND (k.closed IS NOT NULL OR a.archivist<>k.head) ORDER BY a.id''').fetchall():
        if status is not None:
            db.execute('UPDATE libraries SET closed=? WHERE id=?',(year,library))
            record(db,year,'library_closed',old,f'Public archive #{library} closed')
        else:
            db.execute('UPDATE libraries SET archivist=? WHERE id=?',(head,library))
            record(db,year,'archivist_changed',head,f'Became archivist of library #{library}')


def copy_local(db, year):
    chosen=db.execute('''SELECT a.id,a.settlement,a.archivist,m.id,m.technique,m.author
        FROM libraries a JOIN organizations o ON o.home=a.settlement
        JOIN manuscripts m ON m.organization=o.id JOIN sect_charters c ON c.organization=o.id
        JOIN people p ON p.id=m.author JOIN techniques t ON t.id=m.technique
        WHERE a.closed IS NULL AND a.opened<? AND m.expires>=? AND o.dissolved IS NULL
          AND p.death IS NULL AND p.loyalty>=50 AND c.doctrine IN ('archives','outreach')
          AND t.lost_year IS NULL AND (a.id+?)%3=0
          AND NOT EXISTS (SELECT 1 FROM folios f WHERE f.library=a.id AND f.technique=m.technique
              AND f.expires>=? AND f.condition>0)
        ORDER BY a.id,m.written DESC,m.id''',(year,year,year,year+8)).fetchall()
    copied=set()
    for library,home,archivist,manuscript,technique,author in chosen:
        if library in copied or not adjust(db,home,'paper',-2):
            continue
        copied.add(library)
        folio=db.execute('''INSERT INTO folios(library,technique,source_manuscript,copied,expires,condition)
            VALUES(?,?,?,?,?,100)''',(library,technique,manuscript,year,year+34)).lastrowid
        record(db,year,'public_folio_copied',archivist,
               f'Archive #{library} copied technique #{technique} as folio #{folio} with approval from author #{author}')


def circulation(db, year):
    libraries=db.execute('''SELECT a.id,a.settlement,a.archivist FROM libraries a JOIN settlements s ON s.id=a.settlement
        WHERE a.closed IS NULL AND s.shortage=0 AND (a.id+?)%2=0 ORDER BY a.id''',(year,)).fetchall()
    for identity,home,archivist in libraries:
        stock=db.execute('''SELECT f.id,f.technique,t.affinity,t.difficulty,f.condition FROM folios f
            JOIN techniques t ON t.id=f.technique
            WHERE f.library=? AND f.expires>=? AND f.condition>=15 AND t.lost_year IS NULL
            ORDER BY f.copied DESC,f.id LIMIT 10''',(identity,year)).fetchall()
        if not stock:
            continue
        condition={folio:state for folio,_,_,_,state in stock}
        readers=db.execute('''SELECT p.id,p.root,p.physique,p.comprehension,coalesce(a.literacy,0)
            FROM people p LEFT JOIN academic_profiles a ON a.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=16 AND (p.root>0 OR p.physique>0)
              AND (p.comprehension>=70 OR a.literacy>=48)
              AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
            ORDER BY (p.id*4177+?*8191)%100003,p.id LIMIT 10''',(home,year,year)).fetchall()
        for pid,root,physique,skill,literacy in readers:
            for folio,technique,affinity,difficulty,_ in stock:
                if condition[folio]<15 or not compatible(root,physique,affinity) or skill//2+literacy//2<difficulty:
                    continue
                if learn(db,year,pid,technique,mastery=16+literacy//15):
                    db.execute('INSERT INTO archive_visits VALUES(?,?,?,?,1)',(identity,pid,year,folio))
                    condition[folio]-=2
                    db.execute('UPDATE folios SET condition=? WHERE id=?',(condition[folio],folio))
                    record(db,year,'public_folio_read',pid,f'Read folio #{folio} of technique #{technique} in archive #{identity}')
                    break


def arrange(db, year):
    archives=db.execute('''SELECT a.id,b.id,b.settlement FROM libraries a JOIN regional_relations r
        ON (r.first=a.settlement OR r.second=a.settlement) AND r.pact_since IS NOT NULL
        JOIN libraries b ON b.settlement=CASE WHEN r.first=a.settlement THEN r.second ELSE r.first END
        WHERE a.closed IS NULL AND b.closed IS NULL AND (a.id+?)%5=0 ORDER BY a.id,b.id''',(year,)).fetchall()
    for source,destination,home in archives:
        available=db.execute('''SELECT f.id FROM folios f WHERE f.library=? AND f.expires>=? AND f.condition>=32
            AND NOT EXISTS (SELECT 1 FROM folios copy WHERE copy.library=? AND copy.technique=f.technique
                AND copy.expires>=? AND copy.condition>=10)
            AND NOT EXISTS (SELECT 1 FROM archive_copy_agreements p WHERE p.destination=? AND p.folio=f.id
                AND p.delivered IS NULL) ORDER BY f.condition DESC,f.id LIMIT 1''',
            (source,year+2,destination,year,destination)).fetchone()
        if available is None:
            continue
        paid=db.execute('''UPDATE settlement_economy SET treasury=treasury-4
            WHERE settlement=? AND treasury>=4''',(home,)).rowcount
        if paid:
            db.execute('''INSERT INTO archive_copy_agreements(source,destination,folio,signed,fee)
                VALUES(?,?,?,?,4)''',(source,destination,available[0],year))


def receive(db, year):
    for pact,source,target,from_home,home,archivist,status_a,status_b,folio,technique,expires,fee in db.execute('''SELECT
        x.id,x.source,x.destination,a.settlement,b.settlement,b.archivist,a.closed,b.closed,
        f.id,f.technique,f.expires,x.fee FROM archive_copy_agreements x JOIN libraries a ON a.id=x.source
        JOIN libraries b ON b.id=x.destination JOIN folios f ON f.id=x.folio
        WHERE x.delivered IS NULL AND x.signed<? ORDER BY x.id''',(year,)).fetchall():
        connected=db.execute('''SELECT 1 FROM roads WHERE first=? AND second=? AND blocked_until<?''',
                             (*sorted((from_home,home)),year)).fetchone()
        success=status_a is None and status_b is None and expires>=year and connected and adjust(db,home,'paper',-1)
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                   (fee,from_home if success else home))
        db.execute('UPDATE archive_copy_agreements SET delivered=? WHERE id=?',(year,pact))
        if not success:
            continue
        copy=db.execute('''INSERT INTO folios(library,technique,parent_folio,copied,expires,condition)
            VALUES(?,?,?,?,?,85)''',(target,technique,folio,year,year+28)).lastrowid
        record(db,year,'archive_exchange',archivist,f'Archive #{target} received folio #{copy} of technique #{technique}')


def step(db, year):
    keepers(db,year)
    open_archives(db,year)
    receive(db,year)
    copy_local(db,year)
    circulation(db,year)
    arrange(db,year)


def inspect(db, sid):
    for archive,person,opened,closed in db.execute('''SELECT id,archivist,opened,closed FROM libraries
        WHERE settlement=? ORDER BY opened DESC,id DESC LIMIT 12''',(sid,)):
        print(f'Library #{archive} | archivist #{person} | opened {opened}'
              + (f' | closed {closed}' if closed is not None else ''))
        for folio,technique,copied,expires,state in db.execute('''SELECT id,technique,copied,expires,condition
            FROM folios WHERE library=? ORDER BY copied DESC,id DESC LIMIT 25''',(archive,)):
            print(f'  Folio #{folio} | technique #{technique} | copied {copied} | usable through {expires} | condition {state}')
