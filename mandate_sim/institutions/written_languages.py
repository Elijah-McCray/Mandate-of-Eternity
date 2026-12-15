"""Regional written languages and consented archive translations."""
from mandate_sim.economy.workshops import adjust

SCHEMA = """
CREATE TABLE written_languages(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    language TEXT NOT NULL
);
CREATE TABLE language_proficiency(
    person INTEGER NOT NULL REFERENCES people(id),
    language TEXT NOT NULL,
    score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100),
    last_year INTEGER NOT NULL,
    PRIMARY KEY(person,language)
);
CREATE TABLE folio_languages(
    folio INTEGER PRIMARY KEY REFERENCES folios(id),
    language TEXT NOT NULL,
    basis TEXT NOT NULL
);
CREATE TABLE archive_translations(
    id INTEGER PRIMARY KEY,
    folio INTEGER NOT NULL REFERENCES folios(id),
    language TEXT NOT NULL,
    translator INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    source_skill INTEGER NOT NULL CHECK(source_skill>=45),
    quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100),
    UNIQUE(folio,language)
);
CREATE TABLE translation_readings(
    translation INTEGER NOT NULL REFERENCES archive_translations(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    PRIMARY KEY(translation,person,year)
);
CREATE INDEX language_reader_history ON translation_readings(person,year DESC);
"""


def language(db,site):
    row=db.execute('SELECT language FROM written_languages WHERE settlement=?',(site,)).fetchone()
    if row:
        return row[0]
    x,y=db.execute('SELECT x,y FROM settlements WHERE id=?',(site,)).fetchone()
    name=f'Regional script {x//4},{y//4}'
    db.execute('INSERT INTO written_languages VALUES(?,?)',(site,name))
    return name


def folio_language(db,folio):
    visited=set()
    chain=[]
    current=folio
    while current is not None:
        if current in visited:
            raise ValueError('Cyclic folio ancestry')
        visited.add(current)
        known=db.execute('SELECT language FROM folio_languages WHERE folio=?',(current,)).fetchone()
        if known:
            result=known[0]
            break
        row=db.execute("""SELECT f.parent_folio,m.organization,o.home,l.settlement FROM folios f
            JOIN libraries l ON l.id=f.library LEFT JOIN manuscripts m ON m.id=f.source_manuscript
            LEFT JOIN organizations o ON o.id=m.organization WHERE f.id=?""",(current,)).fetchone()
        if not row:
            raise ValueError('Missing folio')
        parent,organization,home,archive=row
        chain.append(current)
        if parent is None:
            result=language(db,home if home is not None else archive)
            break
        current=parent
    for identity in reversed(chain):
        db.execute('INSERT OR IGNORE INTO folio_languages VALUES(?,?,?)',(identity,result,'inferred from source'))
    return result


def skill(db,person,script,year):
    row=db.execute('SELECT score FROM language_proficiency WHERE person=? AND language=?',
                   (person,script)).fetchone()
    if row:
        return row[0]
    home=db.execute('SELECT home FROM people WHERE id=?',(person,)).fetchone()[0]
    return 75 if language(db,home)==script else 0


def prepare(db,year):
    """Readers encounter foreign scripts and skilled archivists can translate them."""
    for library,site,archivist in db.execute('''SELECT id,settlement,archivist FROM libraries
            WHERE closed IS NULL ORDER BY id''').fetchall():
        local=language(db,site)
        stock=db.execute('''SELECT id FROM folios WHERE library=? AND expires>=? AND condition>=15
            ORDER BY condition DESC,id''',(library,year)).fetchall()
        foreign={}
        for (folio,) in stock:
            script=folio_language(db,folio)
            if script!=local:
                foreign.setdefault(script,folio)
        if not foreign:
            continue
        readers=db.execute("""SELECT p.id,p.comprehension FROM people p
            LEFT JOIN academic_profiles a ON a.person=p.id WHERE p.home=? AND p.death IS NULL
              AND p.birth<=?-18 AND (p.comprehension>=60 OR a.literacy>=45)
              AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)
            ORDER BY p.comprehension DESC,p.id LIMIT 8""",(site,year)).fetchall()
        if all(person!=archivist for person,_ in readers):
            keeper_reader=db.execute("""SELECT p.id,p.comprehension FROM people p
                WHERE p.id=? AND p.home=? AND p.death IS NULL
                  AND NOT EXISTS(SELECT 1 FROM away_residents v WHERE v.person=p.id)""",
                (archivist,site)).fetchone()
            if keeper_reader:
                readers.append(keeper_reader)
        for person,comprehension in readers:
            for script in sorted(foreign):
                before=skill(db,person,script,year)
                after=min(75,before+2+comprehension//20)
                db.execute('''INSERT INTO language_proficiency VALUES(?,?,?,?)
                    ON CONFLICT(person,language) DO UPDATE SET score=excluded.score,last_year=excluded.last_year''',
                    (person,script,after,year))
        keeper=db.execute("""SELECT p.comprehension FROM people p WHERE p.id=? AND p.death IS NULL
            AND p.home=? AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)""",
            (archivist,site)).fetchone()
        if not keeper:
            continue
        for script,folio in sorted(foreign.items()):
            source_skill=skill(db,archivist,script,year)
            if source_skill<45 or db.execute('SELECT 1 FROM archive_translations WHERE folio=? AND language=?',
                                             (folio,local)).fetchone():
                continue
            if not adjust(db,site,'paper',-1):
                break
            quality=min(100,(source_skill+keeper[0])//2)
            db.execute('''INSERT INTO archive_translations(folio,language,translator,year,source_skill,quality)
                VALUES(?,?,?,?,?,?)''',(folio,local,archivist,year,source_skill,quality))
            break


def access(db,person,folio,site,year):
    script=folio_language(db,folio)
    if skill(db,person,script,year)>=45:
        return True,None
    local=language(db,site)
    translated=db.execute('''SELECT id FROM archive_translations WHERE folio=? AND language=? AND year<=?''',
                          (folio,local,year)).fetchone()
    return bool(translated),translated[0] if translated else None


def inspect(db,person,page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    for script,score,last in db.execute('SELECT language,score,last_year FROM language_proficiency WHERE person=? ORDER BY language',(person,)):
        print(f'{script} | proficiency {score}/100 | last practiced {last}')
    rows=db.execute('''SELECT r.year,t.id,t.folio,t.translator,t.quality FROM translation_readings r
        JOIN archive_translations t ON t.id=r.translation WHERE r.person=?
        ORDER BY r.year DESC,t.id DESC LIMIT 16 OFFSET ?''',(person,(page-1)*15)).fetchall()
    for year,identity,folio,translator,quality in rows[:15]:
        print(f'{year} | translation #{identity} of folio #{folio} | translator #{translator} | quality {quality}')
    if len(rows)>15:
        print(f'More translation readings on page {page+1}.')

