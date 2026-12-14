"""Public commissions with paid labor, input provenance and versioned recipes."""

from dataclasses import dataclass
import json

from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.population import expertise
from mandate_sim.world import fields
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get


SCHEMA = """
CREATE TABLE process_designs(
    id INTEGER PRIMARY KEY,
    process TEXT NOT NULL,
    revision INTEGER NOT NULL,
    parent INTEGER REFERENCES process_designs(id),
    designer INTEGER REFERENCES people(id),
    year INTEGER NOT NULL,
    ingredients TEXT NOT NULL,
    difficulty INTEGER NOT NULL CHECK(difficulty BETWEEN 0 AND 100),
    stability INTEGER NOT NULL CHECK(stability BETWEEN 0 AND 100),
    lifespan INTEGER NOT NULL CHECK(lifespan>=1),
    UNIQUE(process,revision)
);
CREATE TABLE process_access(
    person INTEGER NOT NULL REFERENCES people(id),
    design INTEGER NOT NULL REFERENCES process_designs(id),
    acquired INTEGER NOT NULL,
    teacher INTEGER REFERENCES people(id),
    source TEXT NOT NULL,
    PRIMARY KEY(person,design)
);
CREATE TABLE production_orders(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    design INTEGER NOT NULL REFERENCES process_designs(id),
    site INTEGER NOT NULL REFERENCES settlements(id),
    operator INTEGER NOT NULL REFERENCES people(id),
    wage INTEGER NOT NULL CHECK(wage>=0),
    settled INTEGER,
    skill INTEGER NOT NULL,
    quality INTEGER,
    chance INTEGER,
    roll INTEGER,
    outcome TEXT
);
CREATE INDEX production_history ON production_orders(operator,design,work);
CREATE INDEX production_open ON production_orders(site,design) WHERE settled IS NULL;
CREATE TABLE service_lots(
    id INTEGER PRIMARY KEY,
    origin INTEGER NOT NULL UNIQUE REFERENCES production_orders(work),
    site INTEGER NOT NULL REFERENCES settlements(id),
    product TEXT NOT NULL,
    quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100),
    created INTEGER NOT NULL,
    expires INTEGER NOT NULL CHECK(expires>created),
    initial INTEGER NOT NULL,
    available INTEGER NOT NULL CHECK(available>=0),
    used INTEGER NOT NULL DEFAULT 0 CHECK(used>=0),
    discarded INTEGER NOT NULL DEFAULT 0 CHECK(discarded>=0),
    CHECK(initial=available+used+discarded)
);
CREATE INDEX ready_service ON service_lots(site,product,expires,id) WHERE available>0;
CREATE TABLE production_inputs(
    work INTEGER NOT NULL REFERENCES production_orders(work),
    line INTEGER NOT NULL,
    material TEXT NOT NULL,
    lot INTEGER REFERENCES service_lots(id),
    units INTEGER NOT NULL CHECK(units>0),
    purity INTEGER NOT NULL,
    potency INTEGER NOT NULL,
    stability INTEGER NOT NULL,
    PRIMARY KEY(work,line)
);
CREATE TABLE service_uses(
    id INTEGER PRIMARY KEY,
    lot INTEGER NOT NULL REFERENCES service_lots(id),
    year INTEGER NOT NULL,
    purpose TEXT NOT NULL,
    subject INTEGER NOT NULL,
    units INTEGER NOT NULL CHECK(units>0),
    detail TEXT NOT NULL
);
CREATE INDEX service_trace ON service_uses(lot,id);
CREATE TABLE professional_skills(
    person INTEGER NOT NULL REFERENCES people(id),
    discipline TEXT NOT NULL,
    execution INTEGER NOT NULL DEFAULT 0,
    precision INTEGER NOT NULL DEFAULT 0,
    diagnosis INTEGER NOT NULL DEFAULT 0,
    theory INTEGER NOT NULL DEFAULT 0,
    instruction INTEGER NOT NULL DEFAULT 0,
    last_work INTEGER NOT NULL,
    PRIMARY KEY(person,discipline)
);
CREATE TABLE process_evidence(
    design INTEGER NOT NULL REFERENCES process_designs(id),
    person INTEGER NOT NULL REFERENCES people(id),
    work INTEGER NOT NULL UNIQUE REFERENCES production_orders(work),
    finding TEXT NOT NULL,
    PRIMARY KEY(design,person,work)
);
CREATE TABLE process_contributors(
    design INTEGER NOT NULL REFERENCES process_designs(id),
    person INTEGER NOT NULL REFERENCES people(id),
    evidence INTEGER NOT NULL REFERENCES production_orders(work),
    PRIMARY KEY(design,person)
);
"""


@dataclass(frozen=True)
class Process:
    discipline: str
    profession: str
    product: str
    inputs: tuple
    difficulty: int
    capacity: int
    lifetime: int
    duration: int = 1
    field_min: int = 0
    taint_max: int = 100


CATALOG = {p.product: p for p in (
    Process('calligraphy','scribe','ink',(('resin',1),('fiber',1)),22,5,8),
    Process('pottery','artisan','vessel',(('ceramics',2),),22,4,15),
    Process('textiles','artisan','wrap',(('cloth',1),('fiber',1)),23,5,8),
    Process('horticulture','farmer','seed bed',(('wood',2),('silverleaf',1)),28,4,6),
    Process('preservation','healer','seal',(('resin',1),('vessel',1)),34,4,12),
    Process('spiritual medicine','healer','poultice',(('silverleaf',2),('wrap',1)),38,4,4,1,20,75),
    Process('husbandry','farmer','fodder',(('red reed',1),('silverleaf',1)),24,5,3),
    Process('cuisine','healer','festival tea',(('red reed',1),('vessel',1)),26,5,4),
    Process('music','artisan','chime',(('fittings',1),('fiber',1)),28,3,15),
    Process('translation','scribe','glossary',(('paper',2),('ink',1)),38,6,25,2),
    Process('inscription','scribe','glyph',(('paper',1),('ink',1)),42,5,9,1,30,70),
    Process('geomancy','scribe','gauge',(('ceramics',1),('glyph',1)),48,8,20,2,30,65),
    Process('formation engineering','artisan','anchor',(('fittings',1),('glyph',1)),50,5,14,2,40,65),
    Process('refinement','artisan','lining',(('resin',1),('wrap',1)),33,4,10),
    Process('construct engineering','artisan','tender',(('fittings',2),('anchor',1)),55,9,25,2,45,60),
    Process('spatial engineering','artisan','folded case',(('lining',1),('glyph',2)),58,5,18,2,60,40),
    Process('remediation','healer','filter',(('cloud moss',1),('vessel',1)),30,4,7),
)}


HERBS = {'red reed', 'silverleaf', 'cloud moss'}


def install(db, year):
    for key, recipe in CATALOG.items():
        if not recipe.inputs or any(units <= 0 for _, units in recipe.inputs):
            raise ValueError(f'Invalid material bill for {key}')
        db.execute("""
            INSERT OR IGNORE INTO process_designs(process,revision,year,ingredients,
                difficulty,stability,lifespan) VALUES(?,1,?,?,?,50,?)
        """, (key, year, json.dumps(recipe.inputs), recipe.difficulty, recipe.lifetime))


def stock(db, site, name, year):
    if name in CATALOG:
        row = db.execute("""
            SELECT sum(available) FROM service_lots
            WHERE site=? AND product=? AND expires>? AND available>0
        """, (site, name, year)).fetchone()
    elif name in HERBS:
        row = db.execute('SELECT stock FROM herb_patches WHERE settlement=? AND herb=?',
                         (site, name)).fetchone()
    else:
        row = db.execute('SELECT units FROM craft_stock WHERE settlement=? AND product=?',
                         (site, name)).fetchone()
    return (row[0] or 0) if row else 0


def consume(db, lot, year, purpose, subject, detail, units=1):
    if units < 1:
        raise ValueError('Service use must be positive')
    changed = db.execute("""
        UPDATE service_lots SET available=available-?,used=used+?
        WHERE id=? AND available>=? AND expires>? AND created<=?
    """, (units, units, lot, units, year, year)).rowcount
    if not changed:
        return False
    db.execute("""
        INSERT INTO service_uses(lot,year,purpose,subject,units,detail) VALUES(?,?,?,?,?,?)
    """, (lot, year, purpose, subject, units, detail))
    return True


def draw(db, work, site, year, ingredients):
    line = 0
    for name, quantity in ingredients:
        if name in CATALOG:
            sources = db.execute("""
                SELECT id,available,quality,expires FROM service_lots WHERE site=? AND product=?
                AND available>0 AND expires>? ORDER BY expires,quality DESC,id
            """, (site, name, year)).fetchall()
            for lot, available, quality, expires in sources:
                take = min(available, quantity)
                if not consume(db, lot, year, 'production', work, name, take):
                    raise tasks.Unavailable('Input already used')
                line += 1
                db.execute('INSERT INTO production_inputs VALUES(?,?,?,?,?,?,?,?)',
                           (work, line, name, lot, take, quality, quality, min(100, 10*(expires-year))))
                quantity -= take
                if not quantity:
                    break
            if quantity:
                raise tasks.Unavailable('Missing intermediate product')
            continue
        if name in HERBS:
            changed = db.execute("""
                UPDATE herb_patches SET stock=stock-?
                WHERE settlement=? AND herb=? AND stock>=?
            """, (quantity, site, name, quantity)).rowcount
            wild, capacity = db.execute("""
                SELECT wild,capacity FROM herb_patches WHERE settlement=? AND herb=?
            """, (site, name)).fetchone() or (0, 1)
            potency = min(100, 25+wild*70//max(1, capacity))
        else:
            changed = db.execute("""
                UPDATE craft_stock SET units=units-?
                WHERE settlement=? AND product=? AND units>=?
            """, (quantity, site, name, quantity)).rowcount
            potency = 50
        if not changed:
            raise tasks.Unavailable('Local stock depleted')
        condition, pollution = db.execute("""
            SELECT condition,pollution FROM field_sources WHERE site=?
        """, (site,)).fetchone()
        line += 1
        db.execute('INSERT INTO production_inputs VALUES(?,?,?,?,?,?,?,?)',
                   (work, line, name, None, quantity, 100-pollution, potency, condition))


def operator(db, site, process, year, design):
    row = db.execute("""
        SELECT p.id,p.comprehension,r.qualified,coalesce(v.score,0),
            coalesce(k.execution,0),coalesce(k.precision,0),coalesce(k.last_work,?),
            a.design
        FROM professions r JOIN people p ON p.id=r.person
        LEFT JOIN vocational_expertise v ON v.person=p.id AND v.trade=r.profession
        LEFT JOIN professional_skills k ON k.person=p.id AND k.discipline=?
        LEFT JOIN process_access a ON a.person=p.id AND a.design=?
        WHERE p.home=? AND p.death IS NULL AND r.profession=? AND p.birth<=?-18
            AND (a.design IS NOT NULL OR (r.qualified=1 OR p.comprehension>=55))
            AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id AND w.status='active')
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
            AND NOT EXISTS(SELECT 1 FROM illness_episodes WHERE person=p.id AND resolved IS NULL)
            AND NOT EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL)
        ORDER BY a.design IS NOT NULL DESC,coalesce(k.execution,0)+coalesce(v.score,0) DESC,
            r.qualified DESC,p.comprehension DESC,p.id LIMIT 1
    """, (year, process.discipline, design, site, process.profession, year)).fetchone()
    if not row:
        return None
    person, mind, trained, experience, execution, precision, recent, known = row
    decay = min(15, max(0, year-recent-10)//3)
    skill = max(1, min(100, mind//2+trained*10+experience//5+execution//5+precision//8-decay))
    return person, skill, bool(known)


def commission(db, site, year, design, slots):
    identity, name, revision, ingredients, difficulty = design
    process = CATALOG[name]
    materials = json.loads(ingredients)
    if any(stock(db, site, item, year)<units for item, units in materials):
        return False
    chosen = operator(db, site, process, year, identity)
    if not chosen:
        return False
    person, skill, known = chosen
    if not known and (revision>1 or skill+12 < difficulty):
        return False
    wage = max(1, process.duration+difficulty//25)
    db.execute('SAVEPOINT commission')
    try:
        if not db.execute("""
            UPDATE settlement_economy SET treasury=treasury-?
            WHERE settlement=? AND treasury>=?
        """, (wage, site, wage+5)).rowcount:
            raise tasks.Unavailable('Insufficient public funds')
        work = tasks.start(db, actor=person, site=site, activity='produce service',
            slot='public workshop', now=scheduler.year_tick(year),
            duration=process.duration*scheduler.DAYS_PER_YEAR, capacity=slots,
            motive=f'public commission for {name}, promised wage {wage}',
            context={'design': identity, 'revision': revision})
        if not work:
            raise tasks.Unavailable('Unavailable work slot')
        if not known:
            db.execute("INSERT INTO process_access VALUES(?,?,?,NULL,'vocational training')",
                       (person, identity, year))
        db.execute("""
            INSERT INTO production_orders(work,design,site,operator,wage,skill)
            VALUES(?,?,?,?,?,?)
        """, (work, identity, site, person, wage, skill))
        draw(db, work, site, year, materials)
        fields.bind(db, work, site, process.field_min, process.taint_max)
        if not fields.suitable(db, work):
            raise tasks.Unavailable('Incompatible local field')
        return True
    except tasks.Unavailable:
        db.execute('ROLLBACK TO commission')
        return False
    finally:
        db.execute('RELEASE commission')


def plan(db, year):
    limit = get(db, 'public-commissions')
    if not limit:
        return
    designs = db.execute("""
        SELECT id,process,revision,ingredients,difficulty FROM process_designs
        ORDER BY process,revision DESC
    """).fetchall()
    for site, infrastructure, pollution in db.execute("""
        SELECT s.id,e.infrastructure,f.pollution FROM settlements s
        JOIN settlement_economy e ON e.settlement=s.id JOIN field_sources f ON f.site=s.id
        WHERE s.shortage=0 AND e.treasury>6 AND s.population>0 ORDER BY s.id
    """).fetchall():
        slots = min(limit, 1+infrastructure//25)
        used = set()
        pending = {row[0] for row in db.execute("""
            SELECT d.process FROM production_orders o JOIN process_designs d ON d.id=o.design
            WHERE o.site=? AND o.settled IS NULL
        """, (site,))}
        ranked = sorted(designs, key=lambda d: (
            0 if d[1]=='filter' and pollution>=20 else 1,
            (list(CATALOG).index(d[1])+site+year)%len(CATALOG), -d[2]))
        for design in ranked:
            name = design[1]
            if name in used or name in pending or stock(db, site, name, year)>=CATALOG[name].capacity:
                continue
            if commission(db, site, year, design, slots):
                used.add(name)
                if len(used)+len(pending) >= slots:
                    break

def pay(db, work, year, earned, outcome):
    row = db.execute("""
        SELECT site,operator,wage FROM production_orders WHERE work=? AND settled IS NULL
    """, (work,)).fetchone()
    if not row:
        raise ValueError('Commission already settled')
    site, person, wage = row
    amount = min(wage, max(0, earned))
    if amount:
        db.execute("""
            INSERT INTO personal_savings(person,amount) VALUES(?,?)
            ON CONFLICT(person) DO UPDATE SET amount=amount+excluded.amount
        """, (person, amount))
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
               (wage-amount, site))
    db.execute('UPDATE production_orders SET settled=?,outcome=? WHERE work=?',
               (year, outcome, work))


def practice(db, person, process, year, quality, success):
    gains = (4 if success else 1, 3 if quality>=60 else 1, 1 if success else 6, 2)
    db.execute("""
        INSERT INTO professional_skills(person,discipline,execution,precision,diagnosis,theory,last_work)
        VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(person,discipline) DO UPDATE SET
            execution=min(100,execution+excluded.execution),
            precision=min(100,precision+excluded.precision),
            diagnosis=min(100,diagnosis+excluded.diagnosis),
            theory=min(100,theory+excluded.theory),last_work=excluded.last_work
    """, (person, process.discipline, *gains, year))
    expertise.credit(db, person, process.profession, year, process.product, 4 if success else 1)


def resolve(db, order):
    year = order.due//scheduler.DAYS_PER_YEAR
    row = db.execute("""
        SELECT d.id,d.process,d.revision,d.difficulty,d.stability,d.lifespan,
            o.wage,o.skill,f.pollution
        FROM production_orders o JOIN process_designs d ON d.id=o.design
        JOIN field_sources f ON f.site=o.site
        JOIN process_access a ON a.person=o.operator AND a.design=d.id
        WHERE o.work=? AND o.operator=? AND o.site=? AND o.settled IS NULL
    """, (order.id, order.actor, order.site)).fetchone()
    if not row or row[0] != order.context['design'] or row[2] != order.context['revision']:
        return tasks.Outcome('design authorization changed', 'interrupted', 0)
    if not fields.suitable(db, order.id):
        return tasks.Outcome('field incompatibility', 'interrupted', 0)
    design, name, revision, difficulty, stability, lifetime, wage, skill, taint = row
    recipe = CATALOG[name]
    purity, potency, preservation = db.execute("""
        SELECT sum(purity*units)/sum(units),sum(potency*units)/sum(units),min(stability)
        FROM production_inputs WHERE work=?
    """, (order.id,)).fetchone()
    if purity is None:
        raise ValueError('No input ledger')
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    rng = rng_for(seed, 'commission', order.actor, order.started, design)
    chance = max(5, min(98, 45+skill-difficulty+stability//5+preservation//10-taint//4))
    roll = rng.randrange(100)
    success = roll < chance
    quality = max(1, min(100, (skill*3+purity+potency+stability)//6+rng.randint(-10,10)))
    db.execute("""
        UPDATE production_orders SET quality=?,chance=?,roll=? WHERE work=?
    """, (quality, chance, roll, order.id))
    practice(db, order.actor, recipe, year, quality, success)
    finding = 'stable' if success and quality>=55 else 'variable' if success else 'failed'
    db.execute('INSERT INTO process_evidence VALUES(?,?,?,?)',
               (design, order.actor, order.id, finding))
    fields.flux(db, order.site, year, 'commission', order.id,
                pressure=recipe.field_min//10, taint=0 if success else 2)
    if not success:
        pay(db, order.id, year, wage//2, 'failed')
        return tasks.Outcome(f'{name} failed at {roll}/{chance}, materials expended', 'failed')
    units = max(1, recipe.capacity*(quality+40)//125)
    lot = db.execute("""
        INSERT INTO service_lots(origin,site,product,quality,created,expires,initial,available)
        VALUES(?,?,?,?,?,?,?,?)
    """, (order.id, order.site, name, quality, year, year+lifetime, units, units)).lastrowid
    pay(db, order.id, year, wage, 'delivered')
    record(db, year, 'service_produced', order.actor,
           f'Produced {units} units of {name} in lot #{lot}, design #{design}')
    return tasks.Outcome(f'{name} lot #{lot}, quality {quality}, earned {wage}')


def reconcile(db, year):
    rows = db.execute("""
        SELECT o.work,w.status FROM production_orders o JOIN work_orders w ON w.id=o.work
        WHERE o.settled IS NULL AND w.status<>'active' ORDER BY o.work
    """).fetchall()
    for work, status in rows:
        pay(db, work, year, 0, status)
    db.execute("""
        UPDATE service_lots SET discarded=discarded+available,available=0
        WHERE expires<=? AND available>0
    """, (year,))


def research(db, year):
    rows = db.execute("""
        SELECT d.id,d.process,d.revision,d.ingredients,d.difficulty,d.stability,d.lifespan,
            o.operator,o.site,o.work
        FROM production_orders o JOIN process_designs d ON d.id=o.design
        JOIN people p ON p.id=o.operator
        WHERE o.settled=? AND o.outcome='delivered' AND o.quality>=60
            AND p.death IS NULL AND p.home=o.site AND d.revision<6
            AND NOT EXISTS(SELECT 1 FROM process_designs n WHERE n.parent=d.id)
        ORDER BY d.id,o.quality DESC,o.work
    """, (year,)).fetchall()
    revised = set()
    for base, product, version, bill, difficulty, stability, life, person, site, work in rows:
        if base in revised:
            continue
        evidence = db.execute("""
            SELECT count(*),sum(e.finding='stable'),sum(e.finding='failed')
            FROM process_evidence e JOIN production_orders o ON o.work=e.work
            WHERE e.design=? AND e.person=? AND o.site=?
        """, (base, person, site)).fetchone()
        if evidence[0]<3 or evidence[1]<2:
            continue
        partners = db.execute("""
            SELECT DISTINCT o.operator,i.lot,o.work FROM production_inputs i
            JOIN service_lots l ON l.id=i.lot JOIN production_orders o ON o.work=l.origin
            JOIN people p ON p.id=o.operator
            WHERE i.work=? AND o.operator<>? AND p.home=? AND p.death IS NULL
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
            ORDER BY o.operator,o.work
        """, (work, person, site)).fetchall()
        if not db.execute("""
            UPDATE craft_stock SET units=units-1 WHERE settlement=? AND product='paper' AND units>0
        """, (site,)).rowcount:
            continue
        reliability = min(95, stability+3+min(5,evidence[2]))
        new_life = life+int(bool(partners))
        new = db.execute("""
            INSERT INTO process_designs(process,revision,parent,designer,year,ingredients,
                difficulty,stability,lifespan) VALUES(?,?,?,?,?,?,?,?,?)
        """, (product, version+1, base, person, year, bill, max(10,difficulty-1),
              reliability, new_life)).lastrowid
        db.execute('INSERT INTO process_contributors VALUES(?,?,?)', (new, person, work))
        for other, lot, source in partners:
            db.execute('INSERT OR IGNORE INTO process_contributors VALUES(?,?,?)', (new, other, source))
        db.execute("INSERT INTO process_access VALUES(?,?,?,NULL,'revision')", (person, new, year))
        record(db, year, 'process_revised', person,
               f'Revised {product} from design #{base} to #{new} after {evidence[0]} trials')
        revised.add(base)


def teach(db, year):
    rows = db.execute("""
        SELECT a.mentor,a.student,x.design,d.process FROM apprenticeships a
        JOIN process_access x ON x.person=a.mentor JOIN process_designs d ON d.id=x.design
        JOIN people p ON p.id=a.mentor JOIN people q ON q.id=a.student
        WHERE a.ended=? AND a.result='qualified' AND p.home=q.home
            AND p.death IS NULL AND q.death IS NULL
            AND EXISTS(SELECT 1 FROM production_orders o WHERE o.operator=a.mentor
                AND o.design=d.id AND o.outcome='delivered')
        ORDER BY a.student,d.revision DESC,x.design
    """, (year,)).fetchall()
    seen = set()
    for teacher, student, design, product in rows:
        if student in seen:
            continue
        if not db.execute("""
            INSERT OR IGNORE INTO process_access VALUES(?,?,?,?,'apprenticeship')
        """, (student, design, year, teacher)).rowcount:
            continue
        seen.add(student)
        db.execute("""
            UPDATE professional_skills SET instruction=min(100,instruction+4)
            WHERE person=? AND discipline=?
        """, (teacher, CATALOG[product].discipline))
        record(db, year, 'process_learned', student, f'Learned design #{design} from #{teacher}')


def inspect(db, person, page):
    if page == 1:
        for name, execution, precision, diagnosis, theory, teaching, last in db.execute("""
            SELECT discipline,execution,precision,diagnosis,theory,instruction,last_work
            FROM professional_skills WHERE person=? ORDER BY discipline
        """, (person,)):
            print(f'{name} | execution {execution}, precision {precision}, diagnosis {diagnosis}, '
                  f'theory {theory}, instruction {teaching} | last practiced {last}')
    for work, design, product, site, skill, roll, chance, quality, status, lot in page_rows(db, """
        SELECT o.work,o.design,d.process,o.site,o.skill,o.roll,o.chance,o.quality,
            w.status,l.id FROM production_orders o JOIN process_designs d ON d.id=o.design
        JOIN work_orders w ON w.id=o.work LEFT JOIN service_lots l ON l.origin=o.work
        WHERE o.operator=? ORDER BY o.work DESC
    """, (person,), page):
        print(f'Work #{work} | {product} design #{design} at #{site} | {status} | skill {skill}')
        if roll is not None:
            print(f'  Roll {roll}/{chance} | quality {quality}' + (f' | lot #{lot}' if lot else ''))


def lot_info(db, lot, page):
    row = db.execute("""
        SELECT l.product,l.site,l.quality,l.created,l.expires,l.initial,l.available,l.used,
            l.discarded,l.origin,o.operator,o.design FROM service_lots l
        JOIN production_orders o ON o.work=l.origin WHERE l.id=?
    """, (lot,)).fetchone()
    if not row:
        print('Unknown lot.')
        return
    name, site, quality, year, expiry, total, left, used, lost, work, person, design = row
    print(f'{name} | quality {quality} | settlement #{site} | {year} to {expiry}')
    print(f'Work #{work} by #{person} | design #{design} | {left}/{total} available, {used} used, {lost} lost')
    for material, amount, source, purity, potency, stability in db.execute("""
        SELECT material,units,lot,purity,potency,stability FROM production_inputs
        WHERE work=? ORDER BY line
    """, (work,)):
        print(f'  {material} x{amount} | purity {purity}, potency {potency}, stability {stability}'
              + (f' | from lot #{source}' if source else ''))
    for year, purpose, subject, units, detail in page_rows(db, """
        SELECT year,purpose,subject,units,detail FROM service_uses WHERE lot=? ORDER BY id DESC
    """, (lot,), page):
        print(f'  {year} {purpose} #{subject} x{units} | {detail}')


def design_info(db, design, page):
    row = db.execute("""
        SELECT process,revision,parent,designer,year,ingredients,difficulty,stability,lifespan
        FROM process_designs WHERE id=?
    """, (design,)).fetchone()
    if not row:
        print('Unknown design.')
        return
    name, version, parent, author, year, bill, difficulty, stability, lifetime = row
    print(f'{name} revision {version} | difficulty {difficulty} | stability {stability} | life {lifetime}')
    if parent:
        print(f'Revised from #{parent} by #{author} in {year}')
    print('Inputs | '+', '.join(f'{qty} {key}' for key, qty in json.loads(bill)))
    for actor, acquired, source, teacher, living in page_rows(db, """
        SELECT a.person,a.acquired,a.source,a.teacher,p.death IS NULL
        FROM process_access a JOIN people p ON p.id=a.person
        WHERE a.design=? ORDER BY a.acquired,a.person
    """, (design,), page):
        print(f'  #{actor} | {acquired} {source}' + (f' from #{teacher}' if teacher else '')
              + (' | deceased' if not living else ''))
