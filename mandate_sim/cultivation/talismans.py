"""Single-use sect talismans and their effect on expedition outcomes."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.economy.workshops import adjust as craft_material


SCHEMA = """
CREATE TABLE talisman_batches(
    id INTEGER PRIMARY KEY, sect INTEGER NOT NULL REFERENCES organizations(id),
    home INTEGER NOT NULL REFERENCES settlements(id), scribe INTEGER NOT NULL REFERENCES people(id),
    inscription TEXT NOT NULL, made INTEGER NOT NULL, expires INTEGER NOT NULL,
    power INTEGER NOT NULL CHECK(power>0), produced INTEGER NOT NULL CHECK(produced>0),
    remaining INTEGER NOT NULL CHECK(remaining BETWEEN 0 AND produced)
);
CREATE INDEX talismans_in_stock ON talisman_batches(sect,expires,id) WHERE remaining>0;
CREATE TABLE talisman_use(
    expedition INTEGER PRIMARY KEY REFERENCES expeditions(id), batch INTEGER NOT NULL REFERENCES talisman_batches(id),
    year INTEGER NOT NULL, effect INTEGER NOT NULL CHECK(effect>0)
);
"""


@dataclass(frozen=True)
class Inscription:
    name: str
    herb: str
    ore: int
    strength: int
    years: int


INSCRIPTIONS=(
    Inscription('Wayfinder Script','cloud moss',1,10,5),
    Inscription('Quiet Boundary','silverleaf',2,14,4),
    Inscription('Clear Horizon','red reed',2,18,3),
)


def choose(db, sid, doctrine, qi):
    stock=dict(db.execute('SELECT herb,stock FROM herb_patches WHERE settlement=?',(sid,)))
    if qi>=76:
        preference=(INSCRIPTIONS[2],INSCRIPTIONS[1],INSCRIPTIONS[0])
    elif doctrine=='expeditions':
        preference=(INSCRIPTIONS[0],INSCRIPTIONS[1])
    else:
        preference=(INSCRIPTIONS[1],INSCRIPTIONS[0])
    for inscription in preference:
        if stock.get(inscription.herb,0)>=4:
            return inscription
    return None


def write(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    db.execute('UPDATE talisman_batches SET remaining=0 WHERE expires<? AND remaining>0',(year,))
    workshops=db.execute('''SELECT o.id,o.home,c.doctrine,s.qi FROM organizations o
        JOIN sect_charters c ON c.organization=o.id JOIN settlements s ON s.id=o.home
        WHERE o.kind='sect' AND o.dissolved IS NULL AND s.shortage=0 AND s.qi>=46 AND (o.id+?)%4=0
          AND NOT EXISTS (SELECT 1 FROM talisman_batches b WHERE b.sect=o.id AND b.remaining>=3)
        ORDER BY o.id''',(year,)).fetchall()
    for sect,sid,doctrine,qi in workshops:
        inscription=choose(db,sid,doctrine,qi)
        if inscription is None:
            continue
        scribe=db.execute('''SELECT p.id,p.comprehension+f.qualified*8 AS skill FROM people p
            JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 21 AND 72 AND f.profession='scribe'
              AND p.comprehension>=62 AND NOT EXISTS (
                  SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS (
                  SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
            ORDER BY skill DESC,p.id LIMIT 1''',(sid,year)).fetchone()
        if scribe is None:
            continue
        cost=inscription.ore
        if not db.execute('UPDATE settlement_economy SET ore=ore-? WHERE settlement=? AND ore>=?',
                          (cost,sid,cost)).rowcount:
            continue
        db.execute('UPDATE herb_patches SET stock=stock-4 WHERE settlement=? AND herb=?',(sid,inscription.herb))
        power=inscription.strength+scribe[1]//15+rng_for(seed,'talisman',sect,year).randint(-3,3)
        quantity=min(4,1+scribe[1]//35)
        if craft_material(db,sid,'paper',-1):
            quantity+=1
        bid=db.execute('''INSERT INTO talisman_batches(sect,home,scribe,inscription,made,expires,
            power,produced,remaining) VALUES(?,?,?,?,?,?,?,?,?)''',
            (sect,sid,scribe[0],inscription.name,year,year+inscription.years,power,quantity,quantity)).lastrowid
        record(db,year,'talismans_written',scribe[0],f'Wrote {quantity} {inscription.name} talismans in batch #{bid}')


def use(db, year, expedition, margin):
    if margin>=50:
        return 0
    batch=db.execute('''SELECT b.id,b.power,e.leader FROM expeditions e
        JOIN talisman_batches b ON b.sect=e.sect
        WHERE e.id=? AND b.remaining>0 AND b.made< ? AND b.expires>=?
        ORDER BY b.expires,b.power DESC,b.id LIMIT 1''',(expedition,year,year)).fetchone()
    if batch is None:
        return 0
    quantity=db.execute('INSERT OR IGNORE INTO talisman_use VALUES(?,?,?,?)',
                        (expedition,batch[0],year,batch[1])).rowcount
    if not quantity:
        return 0
    db.execute('UPDATE talisman_batches SET remaining=remaining-1 WHERE id=?',(batch[0],))
    record(db,year,'talisman_used',batch[2],f'Expedition #{expedition} used a talisman from batch #{batch[0]}')
    return batch[1]


def inspect(db, sect=None):
    for bid,oid,kind,year,power,amount in db.execute('''SELECT id,sect,inscription,made,power,remaining
        FROM talisman_batches WHERE (? IS NULL OR sect=?) ORDER BY made DESC,id DESC LIMIT 40''',(sect,sect)):
        print(f'Batch #{bid} {kind} | sect #{oid} | wrote {year} | power {power} | {amount} available')
