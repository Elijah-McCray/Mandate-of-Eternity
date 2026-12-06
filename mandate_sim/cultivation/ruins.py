"""Persistent ruin clues and recovery of historically lost implements."""

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE TABLE ruins(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    site INTEGER NOT NULL UNIQUE REFERENCES spirit_sites(id), name TEXT NOT NULL, discovered INTEGER NOT NULL,
    integrity INTEGER NOT NULL CHECK(integrity BETWEEN 0 AND 100), surveyed INTEGER,
    opened INTEGER, exhausted INTEGER
);
CREATE TABLE ruin_clues(
    ruin INTEGER NOT NULL REFERENCES ruins(id), kind TEXT NOT NULL, discovered INTEGER NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100), narrative TEXT NOT NULL,
    PRIMARY KEY(ruin,kind)
);
CREATE TABLE ruin_findings(
    id INTEGER PRIMARY KEY, ruin INTEGER NOT NULL REFERENCES ruins(id),
    expedition INTEGER NOT NULL UNIQUE REFERENCES expeditions(id), found INTEGER NOT NULL,
    kind TEXT NOT NULL, artifact INTEGER REFERENCES artifacts(id), quantity INTEGER NOT NULL DEFAULT 0,
    recovered INTEGER, person INTEGER REFERENCES people(id)
);
CREATE UNIQUE INDEX reserved_ruin_artifact ON ruin_findings(artifact) WHERE artifact IS NOT NULL;
"""


def locate(world, year):
    if year<12:
        return
    db=world.db
    seed=int(world.meta('seed'))
    for sid,home,title,richness in db.execute('''SELECT s.id,s.home,s.name,s.richness FROM spirit_sites s
        WHERE s.discovered<? AND s.richness>=30 AND NOT EXISTS (SELECT 1 FROM ruins r WHERE r.site=s.id)
            AND (s.id+?)%5=0 ORDER BY s.id''',(year,year)).fetchall():
        rng=rng_for(seed,'ruin',sid,year)
        if rng.randrange(4):
            continue
        state=min(97,max(18,richness+rng.randrange(-18,16)))
        name='Remains beneath '+title
        identity=db.execute('INSERT INTO ruins(settlement,site,name,discovered,integrity) VALUES(?,?,?,?,?)',
                            (home,sid,name,year,state)).lastrowid
        db.execute('INSERT INTO ruin_clues VALUES(?,?,?,?,?)',
                   (identity,'location',year,min(100,55+state//3),'A damaged chamber was charted near the site.'))
        record(db,year,'ruin_discovered',None,f'Ruin #{identity} recorded near settlement #{home}')


def survey(db, year, expedition, team, result):
    row=db.execute('''SELECT r.id,r.integrity,r.surveyed,r.exhausted FROM ruins r
        JOIN expeditions e ON e.site=r.site WHERE e.id=?''',(expedition,)).fetchone()
    if row is None or row[3] is not None or result<19:
        return False
    identity,integrity,surveyed,_=row
    if surveyed is None:
        db.execute('UPDATE ruins SET surveyed=? WHERE id=?',(year,identity))
        confidence=min(95,40+result//2)
        db.execute('INSERT INTO ruin_clues VALUES(?,?,?,?,?)',
                   (identity,'access',year,confidence,'The party found a passage behind the outer chambers.'))
        record(db,year,'ruin_surveyed',team[0][0],f'Expedition #{expedition} surveyed ruin #{identity}')
        return False
    if result+integrity//5<49:
        db.execute('UPDATE ruins SET integrity=max(1,integrity-7) WHERE id=?',(identity,))
        return False
    return choose_find(db,year,expedition,identity,integrity)


def choose_find(db, year, expedition, identity, integrity):
    candidate=db.execute('''SELECT a.id FROM artifacts a JOIN organizations o ON o.id=a.patron
        JOIN ruins r ON r.settlement=o.home WHERE r.id=? AND a.lost IS NOT NULL AND a.lost<?
          AND NOT EXISTS (SELECT 1 FROM ruin_findings f WHERE f.artifact=a.id)
        ORDER BY a.lost DESC,a.quality DESC,a.id LIMIT 1''',(identity,year)).fetchone()
    if candidate:
        db.execute('''INSERT INTO ruin_findings(ruin,expedition,found,kind,artifact) VALUES(?,?,?,'implement',?)''',
                   (identity,expedition,year,candidate[0]))
    else:
        quantity=max(2,integrity//12)
        db.execute('''INSERT INTO ruin_findings(ruin,expedition,found,kind,quantity)
            VALUES(?,?,?,'fittings',?)''',(identity,expedition,year,quantity))
    db.execute('UPDATE ruins SET opened=?,exhausted=? WHERE id=?',(year,year,identity))
    return True


def deliver(db, year, eid, person, home):
    finding=db.execute('''SELECT id,ruin,kind,artifact,quantity FROM ruin_findings
        WHERE expedition=? AND recovered IS NULL''',(eid,)).fetchone()
    if not finding:
        return
    identity,ruin,kind,artifact,quantity=finding
    if kind=='implement':
        db.execute('UPDATE artifacts SET owner=?,lost=NULL,durability=max(durability,22) WHERE id=? AND lost IS NOT NULL',
                   (person,artifact))
        db.execute('''INSERT INTO artifact_provenance(artifact,year,action,person,settlement)
            VALUES(?,?,\'recovered\',?,?)''',(artifact,year,person,home))
        record(db,year,'artifact_recovered',person,f'Recovered artifact #{artifact} from ruin #{ruin}')
    elif adjust(db,home,'fittings',quantity):
        record(db,year,'ruin_materials_recovered',person,f'Recovered {quantity} fittings from ruin #{ruin}')
    else:
        return
    db.execute('UPDATE ruin_findings SET recovered=?,person=? WHERE id=?',(year,person,identity))


def inspect(db, requested=None):
    for rid,home,site,name,discovered,integrity,viewed,opened in db.execute('''SELECT id,settlement,site,name,
        discovered,integrity,surveyed,opened FROM ruins WHERE (? IS NULL OR id=?)
        ORDER BY discovered DESC,id DESC LIMIT 30''',(requested,requested)):
        print(f'Ruin #{rid} {name} | near #{home} at spirit site #{site} | discovered {discovered} '
              f'| integrity {integrity}' + (f' | surveyed {viewed}' if viewed is not None else '')
              + (f' | opened {opened}' if opened is not None else ''))
        if requested is not None:
            for kind,year,confidence,description in db.execute('''SELECT kind,discovered,confidence,narrative
                FROM ruin_clues WHERE ruin=? ORDER BY discovered,kind''',(rid,)):
                print(f'  {kind} | year {year} | confidence {confidence} | {description}')
            for eid,kind,artifact,quantity,year in db.execute('''SELECT expedition,kind,artifact,quantity,recovered
                FROM ruin_findings WHERE ruin=? ORDER BY found,id''',(rid,)):
                print(f'  Expedition #{eid} found {kind}' +
                      (f' #{artifact}' if artifact is not None else f' x{quantity}')
                      + (f' | recovered {year}' if year is not None else ' | unrecovered'))
