"""Physical folio loans with delayed study and return or loss."""

from mandate_sim.cultivation.cultivation import compatible, learn
from mandate_sim.institutions import written_languages, scripture
from mandate_sim.institutions import archive_bookings
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE folio_loans(
    id INTEGER PRIMARY KEY, folio INTEGER NOT NULL REFERENCES folios(id),
    borrower INTEGER NOT NULL REFERENCES people(id), borrowed INTEGER NOT NULL, due INTEGER NOT NULL,
    closed INTEGER, outcome TEXT CHECK(outcome IN ('returned','lost','unreadable')),
    booking INTEGER UNIQUE REFERENCES archive_bookings(id),
    learned INTEGER NOT NULL DEFAULT 0 CHECK(learned IN (0,1)),
    CHECK(due>borrowed), CHECK((closed IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX folio_on_loan ON folio_loans(folio) WHERE closed IS NULL;
CREATE UNIQUE INDEX borrower_current_loan ON folio_loans(borrower) WHERE closed IS NULL;
CREATE INDEX loans_due ON folio_loans(due,id) WHERE closed IS NULL;
"""


def return_due(db, year):
    rows=db.execute('''SELECT l.id,l.folio,l.borrower,l.borrowed,p.death,p.home,f.technique,f.condition,
        f.expires,a.settlement,a.closed,t.affinity,t.difficulty,p.root,p.physique,p.comprehension,
        coalesce(s.literacy,0) FROM folio_loans l JOIN folios f ON f.id=l.folio
        JOIN libraries a ON a.id=f.library JOIN techniques t ON t.id=f.technique
        JOIN people p ON p.id=l.borrower LEFT JOIN academic_profiles s ON s.person=p.id
        WHERE l.closed IS NULL AND l.due<=? ORDER BY l.due,l.id''',(year,)).fetchall()
    for loan,folio,person,borrowed,death,home,technique,condition,expires,town,closed,affinity,difficulty,root,physique,mind,literacy in rows:
        if death is None and home!=town and year-borrowed<3:
            db.execute('UPDATE folio_loans SET due=? WHERE id=?',(year+1,loan))
            continue
        lost=death is not None or home!=town or closed is not None
        readable=not lost and expires>=year and condition>=15 and compatible(root,physique,affinity)
        learned=False
        if readable and mind//2+literacy//2>=difficulty:
            access,translation=written_languages.access(db,person,folio,town,year)
            if access:
                annotation,clarity=scripture.bonus(db,folio,year)
                learned=learn(db,year,person,technique,mastery=18+literacy//15+clarity,folio=folio)
                if learned and translation is not None:
                    db.execute('INSERT OR IGNORE INTO translation_readings VALUES(?,?,?)',(translation,person,year))
                if learned and annotation is not None:
                    db.execute('INSERT OR IGNORE INTO annotation_readings VALUES(?,?,?,?)',
                               (annotation,person,year,clarity))
        outcome='lost' if lost else 'returned' if readable else 'unreadable'
        db.execute('UPDATE folio_loans SET closed=?,outcome=?,learned=? WHERE id=?',
                   (year,outcome,int(learned),loan))
        booking=db.execute('SELECT booking FROM folio_loans WHERE id=?',(loan,)).fetchone()[0]
        if booking is not None:
            archive_bookings.close(db,booking,year,'fulfilled' if not lost else 'cancelled',outcome)
        db.execute('UPDATE folios SET condition=? WHERE id=?',(0 if lost else max(0,condition-3),folio))
        record(db,year,'folio_loan_'+outcome,person,f'Loan #{loan} of folio #{folio} {outcome}')


def lend(db, year):
    for library,town in db.execute('''SELECT id,settlement FROM libraries WHERE closed IS NULL ORDER BY id''').fetchall():
        folios=db.execute('''SELECT f.id,f.technique,t.affinity,t.difficulty FROM folios f
            JOIN techniques t ON t.id=f.technique WHERE f.library=? AND f.expires>? AND f.condition>=35
              AND t.lost_year IS NULL AND NOT EXISTS(SELECT 1 FROM folio_loans l WHERE l.folio=f.id AND l.closed IS NULL)
            ORDER BY f.condition DESC,f.id LIMIT 8''',(library,year+1)).fetchall()
        if not folios:
            continue
        people=db.execute('''SELECT p.id,p.root,p.physique,p.comprehension,coalesce(a.literacy,0) FROM people p
            LEFT JOIN academic_profiles a ON a.person=p.id WHERE p.home=? AND p.death IS NULL
              AND ?-p.birth>=16 AND (p.root>0 OR p.physique>0)
              AND NOT EXISTS(SELECT 1 FROM folio_loans l WHERE l.borrower=p.id AND l.closed IS NULL)
              AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
            ORDER BY (p.id*379+?)%100003,p.id LIMIT 16''',(town,year,year*127)).fetchall()
        for folio,technique,affinity,difficulty in folios:
            for person,root,physique,mind,literacy in people:
                if not compatible(root,physique,affinity) or mind//2+literacy//2<difficulty:
                    continue
                if db.execute('SELECT 1 FROM knowledge WHERE person=? AND technique=?',(person,technique)).fetchone():
                    continue
                access,_=written_languages.access(db,person,folio,town,year)
                if not access:
                    continue
                archive_bookings.request(db,library,person,folio,'loan',year,year+2)
                people=[row for row in people if row[0]!=person]
                break
    queue=db.execute('''SELECT id,library,person,folio FROM archive_bookings
        WHERE service='loan' AND state='queued' ORDER BY requested,id''').fetchall()
    for booking,library,person,folio in queue:
        available=db.execute('''SELECT 1 FROM folios f JOIN libraries a ON a.id=f.library
            JOIN people p ON p.id=? WHERE f.id=? AND a.id=? AND a.closed IS NULL AND p.death IS NULL
              AND p.home=a.settlement AND f.expires>? AND f.condition>=15
              AND NOT EXISTS(SELECT 1 FROM folio_loans l WHERE l.folio=f.id AND l.closed IS NULL)
              AND NOT EXISTS(SELECT 1 FROM folio_loans l WHERE l.borrower=p.id AND l.closed IS NULL)''',
              (person,folio,library,year)).fetchone()
        if not available:
            archive_bookings.close(db,booking,year,'cancelled','folio or borrower unavailable')
            continue
        if archive_bookings.admit(db,booking,year):
            db.execute('''INSERT INTO folio_loans(folio,borrower,borrowed,due,booking) VALUES(?,?,?,?,?)''',
                       (folio,person,year,year+1,booking))


def inspect(db, person, page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    for identity,folio,borrowed,due,closed,outcome,learned in db.execute('''SELECT id,folio,borrowed,due,closed,
        outcome,learned FROM folio_loans WHERE borrower=? ORDER BY borrowed DESC,id DESC LIMIT 15 OFFSET ?''',
        (person,(page-1)*15)):
        print(f'Loan #{identity} | folio #{folio} | {borrowed} to {closed or due} '
              f'| {outcome or "active"} | learned {bool(learned)}')
