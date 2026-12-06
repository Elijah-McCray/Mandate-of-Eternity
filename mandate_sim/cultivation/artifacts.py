"""Crafted cultivation implements with durable ownership and provenance."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.fauna import infuse
from mandate_sim.economy.workshops import adjust as craft_material
from mandate_sim.population.expertise import proficiency
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE artifacts(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, maker INTEGER NOT NULL REFERENCES people(id),
    patron INTEGER NOT NULL REFERENCES organizations(id), owner INTEGER REFERENCES people(id),
    created INTEGER NOT NULL, affinity INTEGER NOT NULL, quality INTEGER NOT NULL CHECK(quality>0),
    durability INTEGER NOT NULL CHECK(durability BETWEEN 0 AND 100), lost INTEGER,
    CHECK(lost IS NULL OR owner IS NULL)
);
CREATE INDEX artifacts_owner ON artifacts(owner,id) WHERE lost IS NULL;
CREATE INDEX artifacts_patron ON artifacts(patron,created DESC);
CREATE TABLE artifact_provenance(
    id INTEGER PRIMARY KEY, artifact INTEGER NOT NULL REFERENCES artifacts(id), year INTEGER NOT NULL,
    action TEXT NOT NULL, person INTEGER REFERENCES people(id), settlement INTEGER REFERENCES settlements(id)
);
CREATE INDEX provenance_artifact ON artifact_provenance(artifact,year,id);
"""

MODELS = ('Jade Focus','Spirit Compass','Meridian Ring','Stillness Bell','Resonance Tablet')


def provenance(db, year, aid, action, person, settlement):
    db.execute('''INSERT INTO artifact_provenance(artifact,year,action,person,settlement)
        VALUES(?,?,?,?,?)''',(aid,year,action,person,settlement))
    record(db,year,f'artifact_{action}',person,f'Artifact #{aid} {action} in settlement #{settlement}')


def train(db, year, preset):
    db.execute('CREATE TEMP TABLE IF NOT EXISTS implements(owner INTEGER PRIMARY KEY,id INTEGER,gain INTEGER)')
    db.execute('DELETE FROM implements')
    db.execute('''INSERT INTO implements
        WITH candidates AS (
            SELECT a.owner,a.id,a.quality/3+1 AS bonus,row_number() OVER(
                PARTITION BY a.owner ORDER BY a.quality DESC,a.durability DESC,a.id
            ) AS rank
            FROM artifacts a JOIN people p ON p.id=a.owner
            WHERE a.lost IS NULL AND a.durability>0 AND p.death IS NULL
                AND p.realm<4 AND ?-p.birth>=14
                AND (p.root>0 OR p.physique>0) AND (a.affinity=0 OR a.affinity=p.root OR p.physique>0)
                AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
                AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
                AND (?<>'dawn' OR EXISTS (SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.mastery>=15))
        ) SELECT owner,id,bonus FROM candidates WHERE rank=1''',(year,preset))
    db.execute('''UPDATE people SET progress=progress+i.gain FROM implements i WHERE people.id=i.owner''')
    db.execute('UPDATE artifacts SET durability=durability-1 WHERE id IN (SELECT id FROM implements)')


def settle_ownership(db, year):
    from mandate_sim.population.legacies import custodian

    stranded = db.execute('''SELECT a.id,a.owner,o.home,o.leader,o.dissolved,p.home,a.affinity
        FROM artifacts a JOIN organizations o ON o.id=a.patron JOIN people p ON p.id=a.owner
        WHERE a.lost IS NULL AND p.death=? ORDER BY a.id''',(year,)).fetchall()
    for aid, owner, workshop, leader, dissolved, home, affinity in stranded:
        current=db.execute('SELECT home FROM people WHERE id=? AND death IS NULL',(leader,)).fetchone() if leader else None
        if dissolved is None and current is not None:
            db.execute('UPDATE artifacts SET owner=? WHERE id=?',(leader,aid))
            provenance(db,year,aid,'bequeathed',leader,current[0])
            continue
        kin=custodian(db,owner,affinity,year)
        if kin:
            db.execute('UPDATE artifacts SET owner=? WHERE id=?',(kin[0],aid))
            provenance(db,year,aid,'bequeathed',kin[0],kin[1])
        else:
            db.execute('UPDATE artifacts SET owner=NULL,lost=? WHERE id=?',(year,aid))
            provenance(db,year,aid,'lost',owner,home if home is not None else workshop)


def commission(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    workshops=db.execute('''SELECT o.id,o.home,p.id,p.root,s.qi FROM organizations o
        JOIN people p ON p.id=o.leader AND p.home=o.home
        JOIN settlements s ON s.id=o.home
        WHERE o.kind='sect' AND o.dissolved IS NULL AND p.death IS NULL AND p.realm>0
        AND ?-p.birth>=18 AND (o.id+?)%7=0 AND s.shortage=0 AND s.qi>=42
        ORDER BY o.id''',(year,year)).fetchall()
    for sect,home,leader,affinity,qi in workshops:
        smith=db.execute('''SELECT p.id,p.comprehension FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 18 AND 70
            AND f.profession='artisan' AND NOT EXISTS (
                SELECT 1 FROM illness_episodes e WHERE e.person=p.id AND e.resolved IS NULL
            ) ORDER BY p.comprehension DESC,p.id LIMIT 1''',(home,year)).fetchone()
        if smith is None:
            continue
        repair=db.execute('''SELECT a.id,a.owner FROM artifacts a
            JOIN people p ON p.id=a.owner AND p.home=? AND p.death IS NULL
            WHERE a.patron=? AND a.lost IS NULL AND a.durability<65
            ORDER BY a.durability,a.id LIMIT 1''',(home,sect)).fetchone()
        if repair:
            if spend_materials(db,year,home,3,4):
                db.execute('UPDATE artifacts SET durability=min(100,durability+35) WHERE id=?',(repair[0],))
                provenance(db,year,repair[0],'repaired',repair[1],home)
        elif not db.execute('SELECT 1 FROM artifacts WHERE patron=? AND lost IS NULL',(sect,)).fetchone():
            if spend_materials(db,year,home,12,8):
                rng=rng_for(seed,'forge',year,sect)
                name=rng.choice(MODELS)
                quality=4+qi//12+smith[1]//15+rng.randrange(4)+proficiency(db,smith[0],'artisan')//22
                if craft_material(db,home,'fittings',-2):
                    quality+=3
                aid=db.execute('''INSERT INTO artifacts(name,maker,patron,owner,created,affinity,quality,durability)
                    VALUES(?,?,?,?,?,?,?,100)''',(name,smith[0],sect,leader,year,affinity,quality)).lastrowid
                infuse(db,aid,home,year)
                provenance(db,year,aid,'forged',smith[0],home)
                provenance(db,year,aid,'granted',leader,home)


def spend_materials(db, year, home, ore, tools):
    changed=db.execute('''UPDATE settlement_economy SET ore=ore-?,tools=tools-?
        WHERE settlement=? AND ore>=? AND tools>=?''',(ore,tools,home,ore,tools)).rowcount
    if changed:
        db.execute('''UPDATE economy_years SET ore=ore-?,tools=tools-?
            WHERE settlement=? AND year=?''',(ore,tools,home,year))
    return bool(changed)


def inspect_person(db, pid):
    for aid,name,quality,durability in db.execute('''SELECT id,name,quality,durability FROM artifacts
            WHERE owner=? AND lost IS NULL ORDER BY quality DESC,id''',(pid,)):
        print(f'Artifact #{aid} {name} | quality {quality} | durability {durability}/100')


def inspect(db, aid=None, page=1):
    rows=db.execute('''SELECT id,name,maker,patron,owner,created,affinity,quality,durability,lost
        FROM artifacts WHERE (? IS NULL OR id=?) ORDER BY id DESC LIMIT 30 OFFSET ?''',
        (aid,aid,(page-1)*30)).fetchall()
    if not rows:
        print('No matching artifacts.')
    for identity,name,maker,patron,owner,created,affinity,quality,durability,lost in rows:
        print(f'#{identity} {name} | forged {created} by person #{maker} for sect #{patron} '
              f'| affinity {affinity} | quality {quality} | durability {durability}/100'
              + (f' | lost year {lost}' if lost is not None else f' | owner #{owner}'))
    if aid is not None:
        material=db.execute('SELECT material FROM artifact_materials WHERE artifact=?',(aid,)).fetchone()
        if material:
            print(f'  Infused with {material[0]}')
        for year,action,person,home in db.execute('''SELECT year,action,person,settlement
                FROM artifact_provenance WHERE artifact=? ORDER BY year,id''',(aid,)):
            print(f'  Year {year} | {action} | person #{person} | settlement #{home}')
