"""Finite local traces of high-realm trials and their interpretation."""

from mandate_sim.cultivation.dao import WAYS
from mandate_sim.runtime import tasks, scheduler
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get


SCHEMA = """
CREATE TABLE terrain_imprints(
    attempt INTEGER PRIMARY KEY REFERENCES breakthrough_attempts(id),
    site INTEGER NOT NULL REFERENCES settlements(id),
    origin INTEGER NOT NULL REFERENCES events(id),
    principle TEXT NOT NULL,
    formed INTEGER NOT NULL,
    input INTEGER NOT NULL CHECK(input>0),
    scattered INTEGER NOT NULL CHECK(scattered>=0),
    bound INTEGER NOT NULL CHECK(bound>=0),
    weathered INTEGER NOT NULL DEFAULT 0 CHECK(weathered>=0),
    studied INTEGER NOT NULL DEFAULT 0 CHECK(studied>=0),
    intensity INTEGER NOT NULL CHECK(intensity>=0),
    last_year INTEGER NOT NULL,
    faded INTEGER,
    CHECK(input=scattered+bound+weathered+studied+intensity),
    CHECK((intensity=0)=(faded IS NOT NULL))
);
CREATE INDEX local_imprints ON terrain_imprints(site,formed DESC,attempt);
CREATE TABLE trial_residues(
    attempt INTEGER PRIMARY KEY REFERENCES terrain_imprints(attempt),
    substance TEXT NOT NULL,
    quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100),
    units INTEGER NOT NULL CHECK(units>0),
    left_units INTEGER NOT NULL CHECK(left_units>=0),
    spent INTEGER NOT NULL DEFAULT 0 CHECK(spent>=0),
    spoiled INTEGER NOT NULL DEFAULT 0 CHECK(spoiled>=0),
    expires INTEGER NOT NULL,
    CHECK(units=left_units+spent+spoiled)
);
CREATE INDEX perishable_residues ON trial_residues(expires,attempt) WHERE left_units>0;
CREATE TABLE imprint_signals(
    attempt INTEGER NOT NULL REFERENCES terrain_imprints(attempt),
    observer INTEGER NOT NULL REFERENCES people(id),
    noticed INTEGER NOT NULL,
    perceived TEXT NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    PRIMARY KEY(attempt,observer)
);
CREATE INDEX noticed_imprints ON imprint_signals(observer,noticed DESC);
CREATE TABLE imprint_studies(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    attempt INTEGER NOT NULL,
    observer INTEGER NOT NULL,
    completed INTEGER,
    insight INTEGER,
    consumed INTEGER,
    FOREIGN KEY(attempt,observer) REFERENCES imprint_signals(attempt,observer)
);
CREATE INDEX imprint_visits ON imprint_studies(attempt,observer);
CREATE TABLE imprint_weather(
    attempt INTEGER NOT NULL REFERENCES terrain_imprints(attempt),
    year INTEGER NOT NULL,
    lost INTEGER NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY(attempt,year)
);
"""


def form(db, seed, year, person, consumed):
    row = db.execute("""
        SELECT a.id,a.target,a.outcome,a.roll,a.chance,p.home,p.root,s.terrain,s.qi,e.id
        FROM breakthrough_attempts a JOIN people p ON p.id=a.person
        JOIN settlements s ON s.id=p.home
        JOIN events e ON e.person=p.id AND e.year=a.year
            AND e.kind=CASE a.outcome WHEN 'advanced' THEN 'breakthrough' ELSE 'tribulation_setback' END
        WHERE a.person=? AND a.year=? ORDER BY e.id DESC LIMIT 1
    """, (person, year)).fetchone()
    if not row:
        return
    attempt, target, outcome, roll, chance, site, root, terrain, qi, event = row
    if db.execute('SELECT 1 FROM terrain_imprints WHERE attempt=?', (attempt,)).fetchone():
        return
    if consumed < 10 or qi < 45:
        return
    rng = rng_for(seed, 'terrain imprint', person, year, target)
    threshold = get(db, 'imprint-chance')
    if rng.randrange(100) >= threshold:
        return
    matched = [way for way in WAYS if terrain in way.terrain and root in way.affinity]
    local = [way for way in WAYS if terrain in way.terrain]
    if not local:
        return
    way = rng.choice(matched or local)
    # Only the escaping fraction can bind to a site. All other work stays in the trial.
    escaped = min(consumed, 8+target*3+abs(roll-chance)//6)
    intensity = min(escaped//2, 3+qi//15+len(matched))
    bound = 0
    if matched and qi >= 65 and rng.randrange(100) < qi//2:
        bound = min(escaped-intensity, 2*(1+target//2))
    db.execute("""
        INSERT INTO terrain_imprints(attempt,site,origin,principle,formed,input,scattered,
            bound,intensity,last_year) VALUES(?,?,?,?,?,?,?,?,?,?)
    """, (attempt, site, event, way.name, year, escaped, escaped-intensity-bound,
          bound, intensity, year))
    if bound:
        substance = {
            'Renewal': 'echo bark',
            'Resonance': 'celestial glass',
            'Stillness': 'stillwater pearl',
            'Transformation': 'changing ember',
        }[way.name]
        quality = min(100, qi//2+target*8+int(outcome=='advanced')*8)
        db.execute("""
            INSERT INTO trial_residues(attempt,substance,quality,units,left_units,expires)
            VALUES(?,?,?,?,?,?)
        """, (attempt, substance, quality, bound//2, bound//2, year+3+quality//15))
    record(db, year, 'terrain_imprint', person,
           f'Trial #{attempt} left a {way.name} trace at settlement #{site}')


def erode(db, year):
    db.execute("""
        UPDATE trial_residues SET spoiled=spoiled+left_units,left_units=0
        WHERE expires<=? AND left_units>0
    """, (year,))
    rows = db.execute("""
        SELECT i.attempt,i.site,i.intensity,i.formed,s.qi,d.kind,d.intensity
        FROM terrain_imprints i JOIN settlements s ON s.id=i.site
        LEFT JOIN disasters d ON d.settlement=i.site AND d.resolved IS NULL
        WHERE i.faded IS NULL AND i.last_year<? ORDER BY i.attempt
    """, (year,)).fetchall()
    for attempt, site, strength, formed, qi, disaster, severity in rows:
        loss = int((year-formed)%2 == 0) + int(qi < 45)
        if disaster:
            loss += 1+severity//30
        lost = min(strength, loss)
        db.execute("""
            UPDATE terrain_imprints SET intensity=intensity-?,weathered=weathered+?,
                last_year=?,faded=CASE WHEN intensity=? THEN ? END WHERE attempt=?
        """, (lost, lost, year, lost, year, attempt))
        if lost:
            db.execute('INSERT INTO imprint_weather VALUES(?,?,?,?)',
                       (attempt, year, lost, disaster or 'natural dispersion'))
        if lost == strength:
            record(db, year, 'imprint_faded', None, f'Trial #{attempt} at settlement #{site} faded')


def discover(world, year):
    db = world.db
    seed = int(world.meta('seed'))
    rows = db.execute("""
        SELECT i.attempt,i.principle,i.intensity,p.id,p.root,p.comprehension,
            coalesce(x.clarity,0),p.realm,a.person
        FROM terrain_imprints i JOIN breakthrough_attempts a ON a.id=i.attempt
        JOIN people p ON p.home=i.site LEFT JOIN spirit_senses x ON x.person=p.id
        WHERE i.faded IS NULL AND p.death IS NULL AND p.realm>0
            AND (p.id=a.person OR x.clarity>=25 OR p.comprehension>=65)
            AND NOT EXISTS(SELECT 1 FROM imprint_signals z WHERE z.attempt=i.attempt AND z.observer=p.id)
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
            AND NOT EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL)
        ORDER BY i.attempt,p.id
    """).fetchall()
    for attempt, principle, intensity, person, root, mind, clarity, realm, creator in rows:
        rng = rng_for(seed, 'notice trace', attempt, person, year)
        skill = mind//3+clarity//2+realm*4
        if creator != person and rng.randrange(100) >= min(85, intensity*3+skill//2):
            continue
        plausible = [way.name for way in WAYS if root in way.affinity]
        confidence = min(96, skill+2*intensity+(15 if person == creator else 0))
        perceived = principle if rng.randrange(100)<confidence else rng.choice(plausible or ['uncertain'])
        db.execute('INSERT INTO imprint_signals VALUES(?,?,?,?,?)',
                   (attempt, person, year, perceived, confidence))


def plan(world, year):
    db = world.db
    discover(world, year)
    rows = db.execute("""
        SELECT z.attempt,z.observer,p.home,z.perceived,z.confidence
        FROM imprint_signals z JOIN terrain_imprints i ON i.attempt=z.attempt
        JOIN people p ON p.id=z.observer JOIN cultivation_foundations f ON f.person=p.id
        WHERE i.faded IS NULL AND p.home=i.site AND p.death IS NULL AND f.strain<60
            AND z.confidence>=30 AND f.prepared IS NULL
            AND NOT EXISTS(SELECT 1 FROM imprint_studies x
                WHERE x.attempt=z.attempt AND x.observer=z.observer)
            AND NOT EXISTS(SELECT 1 FROM cultivation_regimens WHERE person=p.id AND ended IS NULL)
        ORDER BY z.noticed,z.confidence DESC,(p.id*331+?*733)%4093,z.attempt,z.observer
    """, (year,)).fetchall()
    for attempt, person, site, perceived, confidence in rows:
        work = tasks.start(
            db, actor=person, site=site, slot='inner practice', activity='study imprint',
            now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR,
            context={'attempt': attempt}, qi=2, capacity=5,
            motive=f'perceived {perceived} from trial #{attempt}, confidence {confidence}',
        )
        if work:
            db.execute('INSERT INTO imprint_studies(work,attempt,observer) VALUES(?,?,?)',
                       (work, attempt, person))


def resolve(db, order):
    year = order.due // scheduler.DAYS_PER_YEAR
    attempt = order.context['attempt']
    person = order.actor
    row = db.execute("""
        SELECT i.principle,i.intensity,z.perceived,z.confidence,p.root,
            coalesce(d.understanding,0),coalesce(r.quality,0)
        FROM imprint_signals z JOIN terrain_imprints i ON i.attempt=z.attempt
        JOIN people p ON p.id=z.observer LEFT JOIN dao_insights d
            ON d.person=p.id AND d.way=i.principle
        LEFT JOIN trial_residues r ON r.attempt=i.attempt AND r.left_units>0 AND r.expires>?
        WHERE i.attempt=? AND z.observer=? AND i.site=? AND i.faded IS NULL
    """, (year, attempt, person, order.site)).fetchone()
    if not row:
        return tasks.Outcome('trace no longer accessible', 'interrupted', 25)
    way, intensity, guess, confidence, root, prior, quality = row
    if prior == 100:
        return tasks.Outcome('principle already understood', 'interrupted', 0)
    aligned = any(w.name == way and root in w.affinity for w in WAYS)
    safe = guess == way and confidence >= 50
    use = int(quality>0 and safe and aligned)
    if use:
        db.execute("""
            UPDATE trial_residues SET spent=spent+1,left_units=left_units-1
            WHERE attempt=? AND left_units>0
        """, (attempt,))
    db.execute("""
        UPDATE terrain_imprints SET studied=studied+1,intensity=intensity-1,
            faded=CASE WHEN intensity=1 THEN ? END
        WHERE attempt=? AND intensity>0
    """, (year, attempt))
    if safe:
        gain = min(100-prior, 1+int(aligned)+intensity//4+use*(quality//30))
        db.execute("""
            INSERT INTO dao_insights VALUES(?,?,?,?,?)
            ON CONFLICT(person,way) DO UPDATE SET
                last_year=excluded.last_year,understanding=understanding+excluded.understanding
        """, (person, way, year, year, gain))
        result = tasks.Outcome(f'{way} insight +{gain}, residue consumed {use}')
    else:
        gain = 0
        db.execute("""
            UPDATE cultivation_foundations SET strain=min(100,strain+5) WHERE person=?
        """, (person,))
        result = tasks.Outcome(f'could not interpret {guess}, strain +5', 'failed')
    db.execute("""
        UPDATE imprint_studies SET completed=?,insight=?,consumed=? WHERE work=?
    """, (year, gain, use, order.id))
    return result


def inspect(db, site, page=1):
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""
        SELECT i.attempt,i.formed,i.principle,i.origin,i.input,i.scattered,i.bound,
            i.weathered,i.studied,i.intensity,i.faded,r.substance,r.quality,
            r.left_units,r.spent,r.spoiled,r.expires
        FROM terrain_imprints i LEFT JOIN trial_residues r ON r.attempt=i.attempt
        WHERE i.site=? ORDER BY i.formed DESC,i.attempt DESC LIMIT 12 OFFSET ?
    """, (site, (page-1)*12)).fetchall()
    if not rows:
        print('No imprints on this page.')
    for row in rows:
        attempt, formed, way, event, total, scattered, bound, lost, used, live, faded = row[:11]
        substance, quality, units, spent, spoiled, expiry = row[11:]
        print(f'Trial #{attempt} | event #{event} | {formed} {way} | intensity {live}'
              + (f' | faded {faded}' if faded is not None else ''))
        print(f'  Input {total}, dispersed {scattered}, bound {bound}, weathered {lost}, studied {used}')
        if substance:
            print(f'  {substance} quality {quality} | {units} left, {spent} used, {spoiled} expired | expires {expiry}')
        for person, guess, confidence, gain in db.execute("""
            SELECT z.observer,z.perceived,z.confidence,x.insight FROM imprint_signals z
            LEFT JOIN imprint_studies x ON x.observer=z.observer AND x.attempt=z.attempt
            WHERE z.attempt=? ORDER BY z.noticed,z.observer LIMIT 8
        """, (attempt,)):
            print(f'  #{person} perceived {guess} ({confidence})'
                  + (f' | insight {gain}' if gain is not None else ''))
