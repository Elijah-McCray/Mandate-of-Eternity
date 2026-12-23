"""Sect brewers prepare finite batches and distribute cultivation tonics."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.population.expertise import proficiency
from mandate_sim.society.society import rng_for
from mandate_sim.cultivation import conditions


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

INPUT_SCHEMA = """
CREATE TABLE alchemy_batch_inputs(
    batch INTEGER NOT NULL REFERENCES alchemy_batches(id),
    line INTEGER NOT NULL,
    material TEXT NOT NULL,
    units INTEGER NOT NULL CHECK(units>0),
    source_settlement INTEGER NOT NULL REFERENCES settlements(id),
    certainty TEXT NOT NULL CHECK(certainty IN ('recorded','reconstructed')),
    PRIMARY KEY(batch,line)
);
CREATE INDEX alchemy_input_source ON alchemy_batch_inputs(source_settlement,material,batch);
"""

EXPIRY_SCHEMA = """
CREATE TABLE alchemy_batch_losses(
    batch INTEGER PRIMARY KEY REFERENCES alchemy_batches(id),
    year INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity>0),
    certainty TEXT NOT NULL CHECK(certainty IN ('recorded','reconstructed')),
    cause TEXT NOT NULL
);
CREATE INDEX alchemy_formula_history ON alchemy_batches(formula,made,id);
"""


@dataclass(frozen=True)
class Formula:
    """Formula data and behavior."""
    name: str
    ingredients: tuple
    qi: int
    skill: int
    strength: int
    lifespan: int


FORMULAS = (
    Formula('Meridian Dew', (('cloud moss', 3), ('silverleaf', 3)), 40, 56, 4, 5),
    Formula('Deep Root Tonic', (('cloud moss', 4), ('red reed', 5)), 63, 72, 8, 4),
    Formula('Weathered Spirit Draught', (('cloud moss', 6),
            ('silverleaf', 3), ('red reed', 4)), 78, 84, 12, 3),
)


def brewer_for(db, sid, year):
    """Brewer for.

    Parameters: db, sid, year.
    """
    return db.execute('''SELECT p.id,p.comprehension+f.qualified*8 FROM people p
        JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 22 AND 75
          AND f.profession IN ('healer','artisan') AND NOT EXISTS (
              SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY p.comprehension+f.qualified*8 DESC,p.realm DESC,p.id LIMIT 1''', (sid, year)).fetchone()


def choose_formula(qi, skill, stocks):
    """Choose formula.

    Parameters: qi, skill, stocks.
    """
    for formula in reversed(FORMULAS):
        if qi >= formula.qi and skill >= formula.skill and all(
                stocks.get(herb, 0) >= quantity for herb, quantity in formula.ingredients):
            return formula
    return None


def install_input_history(db):
    """Install input history.

    Parameters: db.
    """
    formulas = {formula.name: formula for formula in FORMULAS}
    for batch, name, site in db.execute('''SELECT
        b.id,
        b.formula,
        b.settlement
    FROM alchemy_batches b
        WHERE NOT EXISTS(SELECT 1 FROM alchemy_batch_inputs i WHERE i.batch=b.id)
        ORDER BY b.id''').fetchall():
        formula = formulas.get(name)
        if formula is None:
            continue
        db.executemany('''INSERT OR IGNORE INTO alchemy_batch_inputs
            (batch,line,material,units,source_settlement,certainty) VALUES(?,?,?,?,?,'reconstructed')''',
                       ((batch, line, material, units, site) for line, (material, units) in enumerate(formula.ingredients, 1)))


def install_expiry_history(db, year):
    """Preserve expired legacy stock as reconstructed loss rather than silently deleting it."""
    rows = db.execute('''SELECT
        id,
        expires,
        remaining
    FROM alchemy_batches
        WHERE remaining>0 AND expires<? ORDER BY id''', (year,)).fetchall()
    for batch, expires, remaining in rows:
        saved = db.execute('''INSERT OR IGNORE INTO alchemy_batch_losses
            (batch,year,quantity,certainty,cause) VALUES(?,?,?,'reconstructed','expired legacy stock')''',
                           (batch, expires + 1, remaining)).rowcount
        db.execute('UPDATE alchemy_batches SET remaining=0 WHERE id=?', (batch,))
        if saved:
            brewer = db.execute('SELECT brewer FROM alchemy_batches WHERE id=?',
                                (batch,)).fetchone()[0]
            record(db, expires + 1, 'tonic_expiry_reconstructed', brewer,
                   f'Reconstructed loss of {remaining} expired doses from alchemy batch #{batch}')


def brew(world, year):
    """Brew.

    Parameters: world, year.
    """
    from mandate_sim.cultivation import alchemy_work

    db = world.db
    seed = int(world.meta('seed'))
    for sect, sid, qi in db.execute('''SELECT
        o.id,
        o.home,
        s.qi
    FROM organizations o
        JOIN settlements s ON s.id=o.home JOIN people p ON p.id=o.leader
        WHERE o.kind='sect' AND o.dissolved IS NULL AND p.death IS NULL AND p.realm>=1
        AND s.shortage=0 AND (o.id+?)%3=0 ORDER BY o.id''', (year,)).fetchall():
        stocks = dict(db.execute('SELECT herb,stock FROM herb_patches WHERE settlement=?', (sid,)))
        brewers = db.execute('''SELECT p.id,p.comprehension+f.qualified*8 FROM people p
            JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 22 AND 75
              AND f.profession IN ('healer','artisan') AND NOT EXISTS (
                  SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY p.comprehension+f.qualified*8 DESC,p.realm DESC,p.id LIMIT 8''', (sid, year)).fetchall()
        for brewer, skill in brewers:
            formula = choose_formula(qi, skill, stocks)
            if formula is None:
                break
            rng = rng_for(seed, 'alchemy', sect, year)
            quality = max(0, min(100, skill // 2 + qi // 3 + rng.randint(-28, 20) +
                                 proficiency(db, brewer, 'healer') // 6))
            if alchemy_work.commission(db, year, sect, sid, brewer, formula, quality):
                break


def distribute(db, year, preset):
    """Distribute.

    Parameters: db, year, preset.
    """
    descriptors = {formula.name: formula for formula in FORMULAS}
    expired = db.execute('''SELECT
        id,
        brewer,
        remaining
    FROM alchemy_batches
        WHERE remaining>0 AND expires<? ORDER BY id''', (year,)).fetchall()
    for batch, brewer, remaining in expired:
        db.execute('''INSERT OR IGNORE INTO alchemy_batch_losses
            (batch,year,quantity,certainty,cause) VALUES(?,?,?,'recorded','shelf life ended')''',
                   (batch, year, remaining))
        db.execute('UPDATE alchemy_batches SET remaining=0 WHERE id=?', (batch,))
        record(db, year, 'tonic_expired', brewer,
               f'{remaining} unused doses expired from alchemy batch #{batch}')
    for batch, sect, sid, kind, quality, remaining in db.execute('''SELECT
        b.id,
        b.sect,
        b.settlement,
        b.formula,
        b.quality,
        b.remaining
    FROM alchemy_batches b JOIN organizations o ON o.id=b.sect
        WHERE b.remaining>0 AND b.made<? AND o.dissolved IS NULL ORDER BY b.expires,b.id''', (year,)).fetchall():
        recipients = db.execute('''SELECT p.id FROM memberships m JOIN people p ON p.id=m.person
            LEFT JOIN sect_responsibilities r ON r.organization=m.organization AND r.person=p.id
            WHERE m.organization=? AND m.kind='sect' AND p.death IS NULL AND p.home=?
              AND ?-p.birth>=16 AND p.realm<10 AND (p.root>0 OR p.physique>0)
              AND (?<>'dawn' OR EXISTS (SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.mastery>=15))
              AND NOT EXISTS (SELECT 1 FROM tonic_consumption g WHERE g.person=p.id AND g.year>=?-4)
              AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
              AND NOT EXISTS (SELECT 1 FROM secluded_studies d WHERE d.person=p.id AND d.ended IS NULL)
              AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
            ORDER BY p.progress+min(12,coalesce(r.merit,0)/3) DESC,p.aptitude DESC,p.id LIMIT ?''',
                                (sect, sid, year, preset, year, remaining)).fetchall()
        bonus = descriptors[kind].strength + quality // 12
        for (pid,) in recipients:
            actual = conditions.consume(db, pid, year, batch, kind, quality, bonus)
            record(db, year, 'tonic_consumed', pid,
                   f'Used {kind} from batch #{batch} (+{actual} progress)')
        db.execute('UPDATE alchemy_batches SET remaining=remaining-? WHERE id=?',
                   (len(recipients), batch))


def inspect(db, sect=None, page=1):
    """Inspect.

    Parameters: db, sect, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    offset = (page - 1) * 25
    rows = db.execute('''SELECT
        id,
        sect,
        formula,
        made,
        quality,
        produced,
        remaining,
        expires
    FROM alchemy_batches WHERE (? IS NULL OR sect=?)
        ORDER BY made DESC,id DESC LIMIT 26 OFFSET ?''', (sect, sect, offset)).fetchall()
    print(f'Alchemy batches page {page}; showing {min(25,len(rows))}')
    for formula, samples, mean_quality, doses, lost in db.execute('''SELECT b.formula,count(*),
        round(avg(b.quality),1),sum(b.produced),coalesce(sum(l.quantity),0)
        FROM alchemy_batches b LEFT JOIN alchemy_batch_losses l ON l.batch=b.id
        WHERE (? IS NULL OR b.sect=?) GROUP BY b.formula ORDER BY b.formula''', (sect, sect)):
        print(f'  Formula history: {formula} | {samples} batches | mean quality {mean_quality} | '
              f'{doses} doses produced, {lost} expired')
    for batch, oid, kind, year, quality, produced, stock, expires in rows[:25]:
        print(f'Batch #{batch} {kind} | sect #{oid} | year {year} | quality {quality} | '
              f'{stock}/{produced} doses | expires {expires}')
        for line, material, units, site, certainty in db.execute('''SELECT
            line,
            material,
            units,
            source_settlement,
            certainty
        FROM alchemy_batch_inputs WHERE batch=? ORDER BY line''', (batch,)):
            print(f'  Input {line}: {material} x{units} from settlement #{site} ({certainty})')
        consumed = db.execute('''SELECT count(*),coalesce(sum(progress),0) FROM tonic_consumption
            WHERE batch=?''', (batch,)).fetchone()
        print(f'  Consumption: {consumed[0]} doses, {consumed[1]} total progress')
        for person, name, used_year, progress in db.execute('''SELECT
            c.person,
            p.name,
            c.year,
            c.progress
        FROM tonic_consumption c JOIN people p ON p.id=c.person
            WHERE c.batch=? ORDER BY c.year,c.person LIMIT 12''', (batch,)):
            print(f'    Person #{person} {name}: year {used_year}, +{progress} progress')
        loss = db.execute('''SELECT
            year,
            quantity,
            certainty,
            cause
        FROM alchemy_batch_losses WHERE batch=?''',
                          (batch,)).fetchone()
        if loss:
            print(f'  Loss: {loss[1]} doses in year {loss[0]} ({loss[2]}: {loss[3]})')
    if len(rows) > 25:
        print(f'More batches: alchemy {sect if sect is not None else ""} {page+1}'.strip())


def inspect_person(db, person):
    """Inspect person.

    Parameters: db, person.
    """
    consumed = db.execute('''SELECT
        c.year,
        c.progress,
        b.id,
        b.formula,
        b.sect
    FROM tonic_consumption c JOIN alchemy_batches b ON b.id=c.batch
        WHERE c.person=? ORDER BY c.year DESC,b.id DESC LIMIT 11''', (person,)).fetchall()
    brewed = db.execute('''SELECT b.id,b.formula,b.made,b.quality,b.produced,b.remaining,
        coalesce(l.quantity,0),l.year FROM alchemy_batches b LEFT JOIN alchemy_batch_losses l ON l.batch=b.id
        WHERE brewer=? ORDER BY made DESC,id DESC LIMIT 11''', (person,)).fetchall()
    if consumed:
        print('Tonic consumption:')
        for year, progress, batch, formula, sect in consumed[:10]:
            print(f'  Year {year}: {formula} batch #{batch}, sect #{sect} (+{progress} progress)')
        if len(consumed) > 10:
            print('  More recorded uses are available in batch history.')
    if brewed:
        print('Alchemy batches brewed:')
        for batch, formula, year, quality, produced, remaining, lost, lost_year in brewed[:10]:
            loss = f', {lost} expired in year {lost_year}' if lost else ''
            print(f'  #{batch} {formula}, year {year}, quality {quality}, '
                  f'{remaining}/{produced} remaining{loss}')
        if len(brewed) > 10:
            print('  More batches are available in the paginated alchemy directory.')
