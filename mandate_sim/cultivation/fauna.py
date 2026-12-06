"""Habitat populations, named spirit beasts and naturally shed materials."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE spirit_habitats(
    settlement INTEGER NOT NULL REFERENCES settlements(id), species TEXT NOT NULL,
    population INTEGER NOT NULL CHECK(population>=0), potential INTEGER NOT NULL CHECK(potential>0),
    disturbance INTEGER NOT NULL DEFAULT 0 CHECK(disturbance BETWEEN 0 AND 100),
    PRIMARY KEY(settlement,species)
);
CREATE TABLE habitat_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), species TEXT NOT NULL, year INTEGER NOT NULL,
    population INTEGER NOT NULL, recruits INTEGER NOT NULL, losses INTEGER NOT NULL, collected INTEGER NOT NULL,
    PRIMARY KEY(settlement,species,year), FOREIGN KEY(settlement,species) REFERENCES spirit_habitats(settlement,species)
);
CREATE TABLE spirit_beasts(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, species TEXT NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id), awakened INTEGER NOT NULL,
    strength INTEGER NOT NULL CHECK(strength>0), vitality INTEGER NOT NULL CHECK(vitality>=0),
    last_moved INTEGER, passed INTEGER
);
CREATE INDEX living_beasts_by_town ON spirit_beasts(settlement,id) WHERE passed IS NULL;
CREATE TABLE beast_sightings(
    beast INTEGER NOT NULL REFERENCES spirit_beasts(id), year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id), observer INTEGER REFERENCES people(id),
    kind TEXT NOT NULL, PRIMARY KEY(beast,year,kind)
);
CREATE TABLE beast_materials(
    settlement INTEGER NOT NULL REFERENCES settlements(id), material TEXT NOT NULL,
    stock INTEGER NOT NULL CHECK(stock>=0), PRIMARY KEY(settlement,material)
);
CREATE TABLE artifact_materials(
    artifact INTEGER PRIMARY KEY REFERENCES artifacts(id),
    settlement INTEGER NOT NULL, material TEXT NOT NULL, year INTEGER NOT NULL,
    FOREIGN KEY(settlement,material) REFERENCES beast_materials(settlement,material)
);
"""


@dataclass(frozen=True)
class Species:
    name: str
    habitat: tuple
    qi: int
    reproduction: int
    material: str
    phases: tuple


SPECIES=(
    Species('Jade Stag',('forest','grassland'),44,14,'shed jade antler',('Dappled','Moss-Crowned','Green')),
    Species('Cloud Crane',('wetland','river valley'),49,18,'cloud feather',('White','Moonlit','Longwing')),
    Species('Glass Lynx',('highland','forest'),61,9,'silver whisker',('Pale','Glimmer','Quiet')),
    Species('Amber Carp',('river valley','wetland'),42,21,'amber scale',('Golden','Redfin','River')),
)


def register(db, sid, terrain, qi, capacity):
    for species in SPECIES:
        if terrain not in species.habitat or qi+10<species.qi:
            continue
        habitat=max(4,min(240,capacity//25+qi//5))
        db.execute('INSERT INTO spirit_habitats VALUES(?,?,?,?,0)',
                   (sid,species.name,habitat//2,habitat))
        db.execute('INSERT INTO beast_materials VALUES(?,?,0)',(sid,species.material))


def install(world):
    for values in world.db.execute('SELECT id,terrain,qi,capacity FROM settlements ORDER BY id').fetchall():
        register(world.db,*values)


def grow(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    species_by_name={species.name:species for species in SPECIES}
    rows=db.execute('''SELECT h.settlement,h.species,h.population,h.potential,h.disturbance,
        s.qi,s.shortage,s.population,e.infrastructure,coalesce(c.damage,0)
        FROM spirit_habitats h JOIN settlements s ON s.id=h.settlement
        JOIN settlement_economy e ON e.settlement=h.settlement
        LEFT JOIN climate_years c ON c.settlement=s.id AND c.year=?
        ORDER BY h.settlement,h.species''',(year,)).fetchall()
    for sid,kind,population,potential,disturbance,qi,shortage,people,works,damage in rows:
        shape=species_by_name[kind]
        rng=rng_for(seed,'habitat',sid,kind,year)
        disturbance=max(0,min(100,disturbance-4+works//18+damage*2+int(shortage>0)))
        ceiling=max(3,potential*(110-disturbance)//100)
        recruits=min(max(0,ceiling-population),population*shape.reproduction//100+rng.randrange(3))
        losses=min(population+recruits,population*(4+disturbance//8+damage)//100)
        living=population+recruits-losses
        gathered=min(10,living//13,max(0,people//45))
        db.execute('UPDATE spirit_habitats SET population=?,disturbance=? WHERE settlement=? AND species=?',
                   (living,disturbance,sid,kind))
        db.execute('UPDATE beast_materials SET stock=min(200,stock+?) WHERE settlement=? AND material=?',
                   (gathered,sid,shape.material))
        db.execute('INSERT INTO habitat_years VALUES(?,?,?,?,?,?,?)',
                   (sid,kind,year,living,recruits,losses,gathered))
        if living>=9 and qi>=shape.qi and rng.randrange(850)<living//12:
            awaken(db,year,sid,qi,shape,rng)


def awaken(db, year, sid, qi, shape, rng):
    if db.execute('''SELECT 1 FROM spirit_beasts WHERE settlement=? AND species=? AND passed IS NULL''',
                  (sid,shape.name)).fetchone():
        return
    strength=20+qi//3+rng.randrange(18)
    name=f'{rng.choice(shape.phases)} {shape.name}'
    bid=db.execute('''INSERT INTO spirit_beasts(name,species,settlement,awakened,strength,vitality)
        VALUES(?,?,?,?,?,?)''',(name,shape.name,sid,year,strength,55+rng.randrange(52))).lastrowid
    sighting(db,year,bid,sid,'awakened')
    record(db,year,'beast_awakened',None,f'{name} #{bid} awakened in settlement #{sid}')


def sighting(db, year, bid, sid, kind):
    observer=db.execute('''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=15 AND f.profession IN ('healer','scribe','farmer')
        ORDER BY p.comprehension DESC,p.id LIMIT 1''',(sid,year)).fetchone()
    db.execute('INSERT OR IGNORE INTO beast_sightings VALUES(?,?,?,?,?)',
               (bid,year,sid,observer[0] if observer else None,kind))


def wander(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    for bid,name,species,sid,vitality,awakened,qi,x,y in db.execute('''SELECT b.id,b.name,b.species,
        b.settlement,b.vitality,b.awakened,s.qi,s.x,s.y FROM spirit_beasts b
        JOIN settlements s ON s.id=b.settlement WHERE b.passed IS NULL ORDER BY b.id''').fetchall():
        rng=rng_for(seed,'beast-wander',bid,year)
        habitat=db.execute('''SELECT disturbance FROM spirit_habitats WHERE settlement=? AND species=?''',
                           (sid,species)).fetchone()
        disruption=habitat[0] if habitat else 35
        stamina=max(0,vitality-(1+disruption//22+max(0,year-awakened-28)//15))
        if stamina==0:
            db.execute('UPDATE spirit_beasts SET vitality=0,passed=? WHERE id=?',(year,bid))
            sighting(db,year,bid,sid,'passed')
            record(db,year,'beast_passed',None,f'{name} #{bid} passed in settlement #{sid}')
            continue
        destination=None
        if rng.randrange(40)<5+disruption//8:
            destination=db.execute('''SELECT t.id,t.qi FROM settlements t JOIN spirit_habitats h ON h.settlement=t.id
                WHERE abs(t.x-?)+abs(t.y-?)=1 AND h.species=? AND h.disturbance<?
                ORDER BY t.qi-h.disturbance DESC,t.id LIMIT 1''',(x,y,species,disruption+10)).fetchone()
        if destination and destination[1]>=qi-10:
            db.execute('UPDATE spirit_beasts SET settlement=?,vitality=?,last_moved=? WHERE id=?',
                       (destination[0],stamina,year,bid))
            sighting(db,year,bid,destination[0],'migrated')
            record(db,year,'beast_migrated',None,f'{name} #{bid} moved from settlement #{sid} to #{destination[0]}')
        else:
            db.execute('UPDATE spirit_beasts SET vitality=?,strength=strength+? WHERE id=?',
                       (stamina,int(qi>=65 and year%4==0),bid))


def inspect(db, sid):
    for species,living,potential,disturbance in db.execute('''SELECT species,population,potential,disturbance
        FROM spirit_habitats WHERE settlement=? ORDER BY species''',(sid,)):
        print(f'{species} | population {living}/{potential} | disturbance {disturbance}')
    for bid,name,strength,vitality,year in db.execute('''SELECT id,name,strength,vitality,awakened
        FROM spirit_beasts WHERE settlement=? AND passed IS NULL ORDER BY id''',(sid,)):
        print(f'Beast #{bid} {name} | awakened {year} | vitality {vitality} | strength {strength}')
    for material,stock in db.execute('SELECT material,stock FROM beast_materials WHERE settlement=? ORDER BY material',
                                    (sid,)):
        print(f'{material} | stock {stock}')


def infuse(db, artifact, sid, year):
    material=db.execute('''SELECT material FROM beast_materials WHERE settlement=? AND stock>0
        ORDER BY stock DESC,material LIMIT 1''',(sid,)).fetchone()
    if material is None:
        return
    db.execute('UPDATE beast_materials SET stock=stock-1 WHERE settlement=? AND material=?',(sid,material[0]))
    db.execute('INSERT INTO artifact_materials VALUES(?,?,?,?)',(artifact,sid,material[0],year))
    db.execute('UPDATE artifacts SET quality=quality+2 WHERE id=?',(artifact,))
