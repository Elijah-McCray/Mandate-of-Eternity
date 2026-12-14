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

INPUT_SCHEMA = """
CREATE TABLE talisman_batch_inputs(
    batch INTEGER NOT NULL REFERENCES talisman_batches(id),
    line INTEGER NOT NULL,
    material TEXT NOT NULL,
    units INTEGER NOT NULL CHECK(units>0),
    source_settlement INTEGER NOT NULL REFERENCES settlements(id),
    certainty TEXT NOT NULL CHECK(certainty IN ('recorded','reconstructed')),
    PRIMARY KEY(batch,line)
);
CREATE INDEX talisman_input_source ON talisman_batch_inputs(source_settlement,material,batch);
"""

EXPIRY_SCHEMA = """
CREATE TABLE talisman_batch_losses(
    batch INTEGER PRIMARY KEY REFERENCES talisman_batches(id),
    year INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity>0),
    certainty TEXT NOT NULL CHECK(certainty IN ('recorded','reconstructed')),
    cause TEXT NOT NULL
);
CREATE INDEX talisman_formula_history ON talisman_batches(inscription,made,id);
CREATE INDEX talisman_use_batch_history ON talisman_use(batch,year,expedition);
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


def install_input_history(db):
    inscriptions={item.name:item for item in INSCRIPTIONS}
    for batch,home,name in db.execute('''SELECT b.id,b.home,b.inscription FROM talisman_batches b
        WHERE NOT EXISTS(SELECT 1 FROM talisman_batch_inputs i WHERE i.batch=b.id)
        ORDER BY b.id''').fetchall():
        inscription=inscriptions.get(name)
        if inscription is None:
            continue
        db.executemany('''INSERT OR IGNORE INTO talisman_batch_inputs
            (batch,line,material,units,source_settlement,certainty) VALUES(?,?,?,?,?,'reconstructed')''',
            ((batch,1,'ore',inscription.ore,home),(batch,2,inscription.herb,4,home)))


def install_expiry_history(db, year):
    """Preserve expired legacy stock as reconstructed loss rather than silently deleting it."""
    rows=db.execute('''SELECT id,scribe,expires,remaining FROM talisman_batches
        WHERE remaining>0 AND expires<? ORDER BY id''',(year,)).fetchall()
    for batch,scribe,expires,remaining in rows:
        saved=db.execute('''INSERT OR IGNORE INTO talisman_batch_losses
            (batch,year,quantity,certainty,cause) VALUES(?,?,?,'reconstructed','expired legacy stock')''',
            (batch,expires+1,remaining)).rowcount
        db.execute('UPDATE talisman_batches SET remaining=0 WHERE id=?',(batch,))
        if saved:
            record(db,expires+1,'talisman_expiry_reconstructed',scribe,
                   f'Reconstructed loss of {remaining} expired talismans from batch #{batch}')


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
    expired=db.execute('''SELECT id,scribe,remaining FROM talisman_batches
        WHERE expires<? AND remaining>0 ORDER BY id''',(year,)).fetchall()
    for batch,scribe,remaining in expired:
        db.execute('''INSERT OR IGNORE INTO talisman_batch_losses
            (batch,year,quantity,certainty,cause) VALUES(?,?,?,'recorded','inscription lifetime ended')''',
            (batch,year,remaining))
        db.execute('UPDATE talisman_batches SET remaining=0 WHERE id=?',(batch,))
        record(db,year,'talisman_expired',scribe,
               f'{remaining} unused talismans expired from batch #{batch}')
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
        paper_used=craft_material(db,sid,'paper',-1)
        if paper_used:
            quantity+=1
        bid=db.execute('''INSERT INTO talisman_batches(sect,home,scribe,inscription,made,expires,
            power,produced,remaining) VALUES(?,?,?,?,?,?,?,?,?)''',
            (sect,sid,scribe[0],inscription.name,year,year+inscription.years,power,quantity,quantity)).lastrowid
        lines=[(bid,1,'ore',cost,sid),(bid,2,inscription.herb,4,sid)]
        if paper_used:
            lines.append((bid,3,'paper',1,sid))
        db.executemany('''INSERT INTO talisman_batch_inputs
            (batch,line,material,units,source_settlement,certainty) VALUES(?,?,?,?,?,'recorded')''',lines)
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


def inspect(db, sect=None, page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    offset=(page-1)*25
    rows=db.execute('''SELECT id,sect,inscription,made,power,produced,remaining,expires
        FROM talisman_batches WHERE (? IS NULL OR sect=?)
        ORDER BY made DESC,id DESC LIMIT 26 OFFSET ?''',(sect,sect,offset)).fetchall()
    print(f'Talisman batches page {page}; showing {min(25,len(rows))}')
    for inscription,samples,mean_power,items,lost in db.execute('''SELECT b.inscription,count(*),
        round(avg(b.power),1),sum(b.produced),coalesce(sum(l.quantity),0)
        FROM talisman_batches b LEFT JOIN talisman_batch_losses l ON l.batch=b.id
        WHERE (? IS NULL OR b.sect=?) GROUP BY b.inscription ORDER BY b.inscription''',(sect,sect)):
        print(f'  Inscription history: {inscription} | {samples} batches | mean power {mean_power} | '
              f'{items} made, {lost} expired')
    for bid,oid,kind,year,power,produced,amount,expires in rows[:25]:
        print(f'Batch #{bid} {kind} | sect #{oid} | wrote {year} | power {power} | '
              f'{amount}/{produced} available | expires {expires}')
        for material,units,site,certainty in db.execute('''SELECT material,units,source_settlement,certainty
            FROM talisman_batch_inputs WHERE batch=? ORDER BY line''',(bid,)):
            print(f'  Input: {material} x{units} from settlement #{site} ({certainty})')
        uses=db.execute('''SELECT count(*),coalesce(sum(effect),0) FROM talisman_use WHERE batch=?''',
                        (bid,)).fetchone()
        print(f'  Expedition use: {uses[0]} times, {uses[1]} total effect')
        for expedition,used_year,effect,leader,name in db.execute('''SELECT u.expedition,u.year,u.effect,e.leader,p.name
            FROM talisman_use u JOIN expeditions e ON e.id=u.expedition
            LEFT JOIN people p ON p.id=e.leader WHERE u.batch=? ORDER BY u.year,u.expedition LIMIT 12''',
            (bid,)):
            print(f'    Expedition #{expedition}: year {used_year}, +{effect} power, '
                  f'leader #{leader} {name or "unknown"}')
        loss=db.execute('''SELECT year,quantity,certainty,cause FROM talisman_batch_losses WHERE batch=?''',
                        (bid,)).fetchone()
        if loss:
            print(f'  Loss: {loss[1]} talismans in year {loss[0]} ({loss[2]}: {loss[3]})')
    if len(rows)>25:
        print(f'More batches: talismans {sect if sect is not None else ""} {page+1}'.strip())


def inspect_person(db, person):
    written=db.execute('''SELECT b.id,b.inscription,b.made,b.power,b.produced,b.remaining,
        coalesce(l.quantity,0),l.year FROM talisman_batches b
        LEFT JOIN talisman_batch_losses l ON l.batch=b.id
        WHERE b.scribe=? ORDER BY b.made DESC,b.id DESC LIMIT 11''',(person,)).fetchall()
    used=db.execute('''SELECT u.expedition,u.year,u.effect,e.sect FROM talisman_use u
        JOIN expeditions e ON e.id=u.expedition WHERE e.leader=? ORDER BY u.year DESC,u.expedition DESC LIMIT 11''',
        (person,)).fetchall()
    if written:
        print('Talisman batches written:')
        for batch,inscription,year,power,produced,remaining,lost,lost_year in written[:10]:
            loss=f', {lost} expired in year {lost_year}' if lost else ''
            print(f'  #{batch} {inscription}, year {year}, power {power}, '
                  f'{remaining}/{produced} remaining{loss}')
        if len(written)>10:
            print('  More batches are available in the paginated talisman directory.')
    if used:
        print('Led expeditions that used talismans:')
        for expedition,year,effect,sect in used[:10]:
            print(f'  Expedition #{expedition}, year {year}, sect #{sect}, talisman effect {effect}')
        if len(used)>10:
            print('  More expedition uses are available in the talisman directory.')
