"""Reciprocal bonds between cultivators and named spirit beasts."""

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE beast_bonds(
    id INTEGER PRIMARY KEY, beast INTEGER NOT NULL REFERENCES spirit_beasts(id), person INTEGER NOT NULL REFERENCES people(id),
    formed INTEGER NOT NULL, intimacy INTEGER NOT NULL CHECK(intimacy BETWEEN 0 AND 100),
    last_contact INTEGER NOT NULL, ended INTEGER, reason TEXT
);
CREATE UNIQUE INDEX living_bond_per_person ON beast_bonds(person) WHERE ended IS NULL;
CREATE UNIQUE INDEX living_bond_per_beast ON beast_bonds(beast) WHERE ended IS NULL;
CREATE TABLE beast_exchange(
    bond INTEGER NOT NULL REFERENCES beast_bonds(id), year INTEGER NOT NULL,
    home INTEGER NOT NULL REFERENCES settlements(id), care INTEGER NOT NULL CHECK(care>=0),
    guidance INTEGER NOT NULL CHECK(guidance>=0), PRIMARY KEY(bond,year)
);
CREATE TABLE expedition_beast_guides(
    expedition INTEGER PRIMARY KEY REFERENCES expeditions(id), beast INTEGER NOT NULL REFERENCES spirit_beasts(id),
    bond INTEGER NOT NULL REFERENCES beast_bonds(id), year INTEGER NOT NULL,
    assistance INTEGER NOT NULL CHECK(assistance>0)
);
"""


def approach(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    candidates=db.execute('''SELECT b.id,b.settlement,b.name,b.species,b.vitality FROM spirit_beasts b
        JOIN settlements s ON s.id=b.settlement WHERE b.passed IS NULL AND b.vitality>=30 AND s.shortage=0
          AND (b.id+?)%4=0 AND NOT EXISTS (
              SELECT 1 FROM beast_bonds a WHERE a.beast=b.id AND (a.ended IS NULL OR a.ended>=?-6))
        ORDER BY b.id''',(year,year)).fetchall()
    for beast,home,name,species,vitality in candidates:
        visitor=db.execute('''SELECT p.id,p.loyalty,p.comprehension,coalesce(z.clarity,0) FROM people p
            LEFT JOIN spirit_senses z ON z.person=p.id WHERE p.home=? AND p.death IS NULL AND p.realm>=1
              AND p.birth<=?-18 AND p.loyalty>=60
              AND (p.physique=1 OR z.clarity>=45 OR EXISTS (
                  SELECT 1 FROM beast_sightings n WHERE n.beast=? AND n.observer=p.id))
              AND NOT EXISTS (SELECT 1 FROM beast_bonds a WHERE a.person=p.id AND a.ended IS NULL)
              AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
            ORDER BY p.loyalty+p.comprehension+coalesce(z.clarity,0) DESC,p.id LIMIT 1''',
            (home,year,beast)).fetchone()
        if not visitor:
            continue
        person,loyalty,comprehension,clarity=visitor
        rng=rng_for(seed,'beast-bond',beast,person,year)
        if rng.randrange(100)>=min(85,loyalty//3+clarity//2+vitality//7):
            continue
        intimacy=min(75,25+loyalty//5+comprehension//12)
        db.execute('INSERT INTO beast_bonds(beast,person,formed,intimacy,last_contact) VALUES(?,?,?,?,?)',
                   (beast,person,year,intimacy,year))
        record(db,year,'spirit_companion',person,f'Befriended {name}, spirit beast #{beast}')


def care(db, year):
    states=db.execute('''SELECT a.id,a.beast,a.person,a.intimacy,a.last_contact,b.settlement,b.passed,b.vitality,
        b.name,p.home,p.death,s.shortage FROM beast_bonds a JOIN spirit_beasts b ON b.id=a.beast
        JOIN people p ON p.id=a.person JOIN settlements s ON s.id=b.settlement
        WHERE a.ended IS NULL AND a.formed<? ORDER BY a.id''',(year,)).fetchall()
    for identity,beast,pid,intimacy,last,location,passed,vitality,name,home,death,shortage in states:
        if passed is not None or death is not None or (home!=location and year-last>=6):
            reason='death' if death is not None or passed is not None else 'separation'
            db.execute('UPDATE beast_bonds SET ended=?,reason=? WHERE id=?',(year,reason,identity))
            record(db,year,'spirit_companion_lost',pid,f'The bond with {name} ended through {reason}')
            continue
        if home!=location or shortage:
            db.execute('UPDATE beast_bonds SET intimacy=max(0,intimacy-3) WHERE id=?',(identity,))
            continue
        treatment=0
        if vitality<65:
            paid=db.execute('''UPDATE herb_patches SET stock=stock-1 WHERE settlement=? AND herb='silverleaf'
                AND stock>=4''',(home,)).rowcount
            if paid:
                treatment=4
                db.execute('UPDATE spirit_beasts SET vitality=vitality+? WHERE id=?',(treatment,beast))
        aid=0
        if intimacy>=50:
            aid=db.execute('''UPDATE qi_channels SET injury=max(0,injury-2) WHERE person=? AND injury>0''',
                           (pid,)).rowcount
        if treatment or aid:
            db.execute('INSERT INTO beast_exchange VALUES(?,?,?,?,?)',(identity,year,home,treatment,aid))
        db.execute('UPDATE beast_bonds SET intimacy=min(100,intimacy+?),last_contact=? WHERE id=?',
                   (2+int(treatment>0),year,identity))


def assistance(db, year, expedition, home, team):
    if not team:
        return 0
    pids=tuple(member[0] for member in team)
    guide=db.execute(f'''SELECT a.id,a.beast,a.intimacy,b.strength FROM beast_bonds a
        JOIN spirit_beasts b ON b.id=a.beast WHERE a.ended IS NULL AND a.intimacy>=58
          AND b.passed IS NULL AND b.settlement=? AND b.vitality>=28
          AND a.person IN ({",".join("?" for _ in pids)})
        ORDER BY a.intimacy+b.strength DESC,b.id LIMIT 1''',(home,*pids)).fetchone()
    if not guide:
        return 0
    identity,beast,intimacy,strength=guide
    gain=max(2,min(10,intimacy//19+strength//25))
    discipline=db.execute('''SELECT skill FROM beast_disciplines
        WHERE beast=? AND discipline='sky pathfinder' AND skill>=40''',(beast,)).fetchone()
    bonus=min(3,discipline[0]//30) if discipline else 0
    gain+=bonus
    db.execute('INSERT INTO expedition_beast_guides VALUES(?,?,?,?,?)',(expedition,beast,identity,year,gain))
    if bonus:
        db.execute('INSERT INTO beast_discipline_guidance VALUES(?,?,?,?)',
                   (expedition,beast,discipline[0],bonus))
    db.execute('UPDATE spirit_beasts SET vitality=vitality-2 WHERE id=?',(beast,))
    return gain


def step(world, year):
    care(world.db,year)
    approach(world,year)


def inspect(db, pid):
    for identity,beast,name,year,intimacy,ended,reason in db.execute('''SELECT a.id,a.beast,b.name,a.formed,
        a.intimacy,a.ended,a.reason FROM beast_bonds a JOIN spirit_beasts b ON b.id=a.beast
        WHERE a.person=? ORDER BY a.formed DESC,a.id DESC LIMIT 15''',(pid,)):
        print(f'Bond #{identity} | {name} #{beast} | formed {year} | closeness {intimacy}/100'
              +(f' | ended {ended}: {reason}' if ended is not None else ''))
