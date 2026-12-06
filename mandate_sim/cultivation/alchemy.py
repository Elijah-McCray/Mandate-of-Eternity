"""Sect brewers prepare finite batches and distribute cultivation tonics."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.population.expertise import proficiency
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE alchemy_batches(
    id INTEGER PRIMARY KEY, sect INTEGER NOT NULL REFERENCES organizations(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), brewer INTEGER NOT NULL REFERENCES people(id),
    formula TEXT NOT NULL, made INTEGER NOT NULL, expires INTEGER NOT NULL,
    quality INTEGER NOT NULL CHECK(quality BETWEEN 0 AND 100),
    produced INTEGER NOT NULL CHECK(produced>=0), remaining INTEGER NOT NULL CHECK(remaining>=0),
    CHECK(remaining<=produced)
);
CREATE INDEX available_tonics ON alchemy_batches(sect,expires,remaining) WHERE remaining>0;
CREATE TABLE tonic_consumption(
    person INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    batch INTEGER NOT NULL REFERENCES alchemy_batches(id), progress INTEGER NOT NULL CHECK(progress>0),
    PRIMARY KEY(person,year)
);
CREATE INDEX tonic_batch ON tonic_consumption(batch,person);
"""


@dataclass(frozen=True)
class Formula:
    name: str
    ingredients: tuple
    qi: int
    skill: int
    strength: int
    lifespan: int


FORMULAS=(
    Formula('Meridian Dew',(('cloud moss',3),('silverleaf',3)),40,56,4,5),
    Formula('Deep Root Tonic',(('cloud moss',4),('red reed',5)),63,72,8,4),
    Formula('Weathered Spirit Draught',(('cloud moss',6),('silverleaf',3),('red reed',4)),78,84,12,3),
)


def brewer_for(db, sid, year):
    return db.execute('''SELECT p.id,p.comprehension+f.qualified*8 FROM people p
        JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 22 AND 75
          AND f.profession IN ('healer','artisan') AND NOT EXISTS (
              SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY p.comprehension+f.qualified*8 DESC,p.realm DESC,p.id LIMIT 1''',(sid,year)).fetchone()


def choose_formula(qi, skill, stocks):
    for formula in reversed(FORMULAS):
        if qi>=formula.qi and skill>=formula.skill and all(
                stocks.get(herb,0)>=quantity for herb,quantity in formula.ingredients):
            return formula
    return None


def brew(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    for sect,sid,qi in db.execute('''SELECT o.id,o.home,s.qi FROM organizations o
        JOIN settlements s ON s.id=o.home JOIN people p ON p.id=o.leader
        WHERE o.kind='sect' AND o.dissolved IS NULL AND p.death IS NULL AND p.realm>=1
        AND s.shortage=0 AND (o.id+?)%3=0 ORDER BY o.id''',(year,)).fetchall():
        brewer=brewer_for(db,sid,year)
        if brewer is None:
            continue
        stocks=dict(db.execute('SELECT herb,stock FROM herb_patches WHERE settlement=?',(sid,)))
        formula=choose_formula(qi,brewer[1],stocks)
        if formula is None:
            continue
        rng=rng_for(seed,'alchemy',sect,year)
        quality=max(0,min(100,brewer[1]//2+qi//3+rng.randint(-28,20)+proficiency(db,brewer[0],'healer')//6))
        for herb,quantity in formula.ingredients:
            db.execute('UPDATE herb_patches SET stock=stock-? WHERE settlement=? AND herb=?',
                       (quantity,sid,herb))
        yield_count=min(8,2+quality//18) if quality>=28 else 0
        batch=db.execute('''INSERT INTO alchemy_batches(sect,settlement,brewer,formula,made,
            expires,quality,produced,remaining) VALUES(?,?,?,?,?,?,?,?,?)''',
            (sect,sid,brewer[0],formula.name,year,year+formula.lifespan,quality,yield_count,yield_count)).lastrowid
        record(db,year,'tonic_brewed' if yield_count else 'alchemy_failed',brewer[0],
               f'{formula.name} batch #{batch} yielded {yield_count} doses for sect #{sect}')


def distribute(db, year, preset):
    descriptors={formula.name:formula for formula in FORMULAS}
    db.execute('UPDATE alchemy_batches SET remaining=0 WHERE remaining>0 AND expires<?',(year,))
    for batch,sect,sid,kind,quality,remaining in db.execute('''SELECT b.id,b.sect,b.settlement,
        b.formula,b.quality,b.remaining FROM alchemy_batches b JOIN organizations o ON o.id=b.sect
        WHERE b.remaining>0 AND b.made<? AND o.dissolved IS NULL ORDER BY b.expires,b.id''',(year,)).fetchall():
        recipients=db.execute('''SELECT p.id FROM memberships m JOIN people p ON p.id=m.person
            LEFT JOIN sect_responsibilities r ON r.organization=m.organization AND r.person=p.id
            WHERE m.organization=? AND m.kind='sect' AND p.death IS NULL AND p.home=?
              AND ?-p.birth>=16 AND p.realm<4 AND (p.root>0 OR p.physique>0)
              AND (?<>'dawn' OR EXISTS (SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.mastery>=15))
              AND NOT EXISTS (SELECT 1 FROM tonic_consumption g WHERE g.person=p.id AND g.year>=?-4)
              AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
            ORDER BY p.progress+min(12,coalesce(r.merit,0)/3) DESC,p.aptitude DESC,p.id LIMIT ?''',
            (sect,sid,year,preset,year,remaining)).fetchall()
        bonus=descriptors[kind].strength+quality//12
        for (pid,) in recipients:
            db.execute('INSERT INTO tonic_consumption VALUES(?,?,?,?)',(pid,year,batch,bonus))
            db.execute('UPDATE people SET progress=progress+? WHERE id=?',(bonus,pid))
            record(db,year,'tonic_consumed',pid,f'Used {kind} from batch #{batch} (+{bonus} progress)')
        db.execute('UPDATE alchemy_batches SET remaining=remaining-? WHERE id=?',(len(recipients),batch))


def inspect(db, sect=None):
    for batch,oid,kind,year,quality,produced,stock in db.execute('''SELECT id,sect,formula,made,quality,
        produced,remaining FROM alchemy_batches WHERE (? IS NULL OR sect=?)
        ORDER BY made DESC,id DESC LIMIT 35''',(sect,sect)):
        print(f'Batch #{batch} {kind} | sect #{oid} | year {year} | quality {quality} | {stock}/{produced} doses')
