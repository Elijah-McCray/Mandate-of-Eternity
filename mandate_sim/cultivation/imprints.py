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

RESIDUE_CUSTODY_SCHEMA = """
CREATE TABLE trial_residue_custody(
    attempt INTEGER PRIMARY KEY REFERENCES trial_residues(attempt),
    organization INTEGER NOT NULL REFERENCES organizations(id),
    since INTEGER NOT NULL,
    units INTEGER NOT NULL CHECK(units>0),
    remaining INTEGER NOT NULL CHECK(remaining>=0 AND remaining<=units),
    released INTEGER,
    certainty TEXT NOT NULL CHECK(certainty IN ('recorded','reconstructed'))
);
CREATE INDEX held_trial_residues ON trial_residue_custody(organization,released,attempt);
"""


def residue_custodian(db, site, creator):
    """Residue custodian.

    Parameters: db, site, creator.
    """
    row = db.execute('''SELECT o.id FROM memberships m JOIN organizations o ON o.id=m.organization
        WHERE m.person=? AND o.home=? AND o.dissolved IS NULL
          AND EXISTS (SELECT 1 FROM memberships active JOIN people p ON p.id=active.person
              WHERE active.organization=o.id AND p.death IS NULL)
        ORDER BY (o.kind='sect') DESC,o.id LIMIT 1''', (creator, site)).fetchone()
    return row[0] if row else None


def assign_residue_custody(db, attempt, site, creator, year, quantity, certainty='recorded'):
    """Assign residue custody.

    Parameters: db, attempt, site, creator, year, quantity, certainty.
    """
    if quantity <= 0:
        return False
    organization = residue_custodian(db, site, creator)
    if organization is None:
        return False
    inserted = db.execute('''INSERT OR IGNORE INTO trial_residue_custody
        (attempt,organization,since,units,remaining,released,certainty)
        VALUES(?,?,?,?,?,NULL,?)''', (attempt, organization, year, quantity, quantity, certainty)).rowcount
    if inserted:
        record(db, year, 'residue_custody_assigned' if certainty == 'recorded' else 'residue_custody_reconstructed',
               creator, f'Organization #{organization} took custody of {quantity} units of trial residue #{attempt}')
    return bool(inserted)


def install_residue_custody(db, year):
    """Install residue custody.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        r.attempt,
        i.site,
        a.person,
        r.left_units,
        r.expires
    FROM trial_residues r JOIN terrain_imprints i ON i.attempt=r.attempt
        JOIN breakthrough_attempts a ON a.id=r.attempt
        WHERE r.left_units>0 AND NOT EXISTS(
            SELECT 1 FROM trial_residue_custody c WHERE c.attempt=r.attempt)
        ORDER BY r.attempt''').fetchall()
    for attempt, site, creator, left_units, expires in rows:
        assign_residue_custody(db, attempt, site, creator, year, left_units, 'reconstructed')


def reconcile_residue_custody(db, year):
    """Reconcile residue custody.

    Parameters: db, year.
    """
    for attempt, organization, leader, dissolved in db.execute('''SELECT
        c.attempt,
        c.organization,
        o.leader,
        o.dissolved
    FROM trial_residue_custody c JOIN organizations o ON o.id=c.organization
        WHERE c.released IS NULL AND (o.dissolved IS NOT NULL OR NOT EXISTS(
            SELECT 1 FROM memberships m JOIN people p ON p.id=m.person
            WHERE m.organization=o.id AND p.death IS NULL)) ORDER BY c.attempt''').fetchall():
        db.execute('UPDATE trial_residue_custody SET released=? WHERE attempt=?', (year, attempt))
        record(db, year, 'residue_custody_released', leader,
               f'Custody of trial residue #{attempt} was released after organization #{organization} ' +
               ('dissolved' if dissolved is not None else 'lost its living members'))


def form(db, seed, year, person, consumed):
    """Form.

    Parameters: db, seed, year, person, consumed.
    """
    row = db.execute("""SELECT
        a.id,
        a.target,
        a.outcome,
        a.roll,
        a.chance,
        p.home,
        p.root,
        s.terrain,
        s.qi,
        e.id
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
    escaped = min(consumed, 8 + target * 3 + abs(roll - chance) // 6)
    intensity = min(escaped // 2, 3 + qi // 15 + len(matched))
    bound = 0
    if matched and qi >= 65 and rng.randrange(100) < qi // 2:
        bound = min(escaped - intensity, 2 * (1 + target // 2))
    db.execute("""
        INSERT INTO terrain_imprints(attempt,site,origin,principle,formed,input,scattered,
            bound,intensity,last_year) VALUES(?,?,?,?,?,?,?,?,?,?)
    """, (attempt, site, event, way.name, year, escaped, escaped - intensity - bound,
          bound, intensity, year))
    if bound:
        substance = {
            'Renewal': 'echo bark',
            'Resonance': 'celestial glass',
            'Stillness': 'stillwater pearl',
            'Transformation': 'changing ember',
        }[way.name]
        quality = min(100, qi // 2 + target * 8 + int(outcome == 'advanced') * 8)
        db.execute("""
            INSERT INTO trial_residues(attempt,substance,quality,units,left_units,expires)
            VALUES(?,?,?,?,?,?)
        """, (attempt, substance, quality, bound // 2, bound // 2, year + 3 + quality // 15))
        assign_residue_custody(db, attempt, site, person, year, bound // 2)
    record(db, year, 'terrain_imprint', person,
           f'Trial #{attempt} left a {way.name} trace at settlement #{site}')


def erode(db, year):
    """Erode.

    Parameters: db, year.
    """
    reconcile_residue_custody(db, year)
    expired = db.execute('''SELECT
        attempt,
        left_units
    FROM trial_residues
        WHERE expires<=? AND left_units>0 ORDER BY attempt''', (year,)).fetchall()
    for attempt, left in expired:
        db.execute('UPDATE trial_residues SET spoiled=spoiled+?,left_units=0 WHERE attempt=?',
                   (left, attempt))
        db.execute('''UPDATE trial_residue_custody SET remaining=max(0,remaining-?),
            released=coalesce(released,?) WHERE attempt=?''', (left, year, attempt))
        record(db, year, 'residue_spoiled', None,
               f'{left} remaining units of trial residue #{attempt} spoiled at expiry')
    rows = db.execute("""SELECT
        i.attempt,
        i.site,
        i.intensity,
        i.formed,
        s.qi,
        d.kind,
        d.intensity
    FROM terrain_imprints i JOIN settlements s ON s.id=i.site
        LEFT JOIN disasters d ON d.settlement=i.site AND d.resolved IS NULL
        WHERE i.faded IS NULL AND i.last_year<? ORDER BY i.attempt
    """, (year,)).fetchall()
    for attempt, site, strength, formed, qi, disaster, severity in rows:
        loss = int((year - formed) % 2 == 0) + int(qi < 45)
        if disaster:
            loss += 1 + severity // 30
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
    """Discover.

    Parameters: world, year.
    """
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
        skill = mind // 3 + clarity // 2 + realm * 4
        if creator != person and rng.randrange(100) >= min(85, intensity * 3 + skill // 2):
            continue
        plausible = [way.name for way in WAYS if root in way.affinity]
        confidence = min(96, skill + 2 * intensity + (15 if person == creator else 0))
        perceived = principle if rng.randrange(
            100) < confidence else rng.choice(plausible or ['uncertain'])
        db.execute('INSERT INTO imprint_signals VALUES(?,?,?,?,?)',
                   (attempt, person, year, perceived, confidence))


def plan(world, year):
    """Plan.

    Parameters: world, year.
    """
    db = world.db
    reconcile_residue_custody(db, year)
    discover(world, year)
    rows = db.execute("""SELECT
        z.attempt,
        z.observer,
        p.home,
        z.perceived,
        z.confidence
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
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    attempt = order.context['attempt']
    person = order.actor
    row = db.execute("""
        SELECT i.principle,i.intensity,z.perceived,z.confidence,p.root,
            coalesce(d.understanding,0),coalesce(r.quality,0),c.organization,c.released,
            EXISTS(SELECT 1 FROM memberships m WHERE m.person=p.id AND m.organization=c.organization)
        FROM imprint_signals z JOIN terrain_imprints i ON i.attempt=z.attempt
        JOIN people p ON p.id=z.observer LEFT JOIN dao_insights d
            ON d.person=p.id AND d.way=i.principle
        LEFT JOIN trial_residues r ON r.attempt=i.attempt AND r.left_units>0 AND r.expires>?
        LEFT JOIN trial_residue_custody c ON c.attempt=i.attempt
        WHERE i.attempt=? AND z.observer=? AND i.site=? AND i.faded IS NULL
    """, (year, attempt, person, order.site)).fetchone()
    if not row:
        return tasks.Outcome('trace no longer accessible', 'interrupted', 25)
    way, intensity, guess, confidence, root, prior, quality, custodian, released, member = row
    if prior == 100:
        return tasks.Outcome('principle already understood', 'interrupted', 0)
    aligned = any(w.name == way and root in w.affinity for w in WAYS)
    safe = guess == way and confidence >= 50
    has_access = custodian is None or released is not None or member
    use = int(quality > 0 and safe and aligned and has_access)
    if use:
        db.execute("""
            UPDATE trial_residues SET spent=spent+1,left_units=left_units-1
            WHERE attempt=? AND left_units>0
        """, (attempt,))
        db.execute('''UPDATE trial_residue_custody SET remaining=max(0,remaining-1)
            WHERE attempt=?''', (attempt,))
    db.execute("""
        UPDATE terrain_imprints SET studied=studied+1,intensity=intensity-1,
            faded=CASE WHEN intensity=1 THEN ? END
        WHERE attempt=? AND intensity>0
    """, (year, attempt))
    if safe:
        gain = min(100 - prior, 1 + int(aligned) + intensity // 4 + use * (quality // 30))
        db.execute("""
            INSERT INTO dao_insights VALUES(?,?,?,?,?)
            ON CONFLICT(person,way) DO UPDATE SET
                last_year=excluded.last_year,understanding=understanding+excluded.understanding
        """, (person, way, year, year, gain))
        if intensity >= 8 and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'"
        ).fetchone():
            from mandate_sim.society import news
            news.add_notice(db, year, order.site, 'discovery',
                            f'Strong {way} imprint #{attempt} studied at settlement #{order.site} (Dao +{gain})',
                            witness=person, lifetime=7)
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
        ).fetchone():
            principle = db.execute(
                """SELECT d.id FROM discovered_principles d JOIN world_laws l ON l.id=d.law_id
                   WHERE d.site=? AND (lower(l.concept_a)=lower(?) OR lower(l.concept_b)=lower(?))
                   ORDER BY d.confidence DESC, d.id LIMIT 1""",
                (order.site, way, way),
            ).fetchone()
            if principle:
                db.execute(
                    """INSERT INTO law_observations(principle,observer,site,year,measured_gain,measured_strain,note)
                       VALUES(?,?,?,?,?,?,?)""",
                    (principle[0], person, order.site, year, gain,
                     0, f'imprint study #{attempt} ({way})'),
                )
                db.execute(
                    'UPDATE discovered_principles SET confidence=min(100,confidence+2) WHERE id=?',
                    (principle[0],),
                )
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
    """Inspect.

    Parameters: db, site, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        i.attempt,
        i.formed,
        i.principle,
        i.origin,
        i.input,
        i.scattered,
        i.bound,
        i.weathered,
        i.studied,
        i.intensity,
        i.faded,
        r.substance,
        r.quality,
        r.left_units,
        r.spent,
        r.spoiled,
        r.expires,
        c.organization,
        c.since,
        c.remaining,
        c.released,
        c.certainty,
        o.name
    FROM terrain_imprints i LEFT JOIN trial_residues r ON r.attempt=i.attempt
        LEFT JOIN trial_residue_custody c ON c.attempt=i.attempt
        LEFT JOIN organizations o ON o.id=c.organization
        WHERE i.site=? ORDER BY i.formed DESC,i.attempt DESC LIMIT 12 OFFSET ?
    """, (site, (page - 1) * 12)).fetchall()
    if not rows:
        print('No imprints on this page.')
    for row in rows:
        attempt, formed, way, event, total, scattered, bound, lost, used, live, faded = row[:11]
        substance, quality, units, spent, spoiled, expiry = row[11:17]
        organization, since, held, released, certainty, custodian_name = row[17:]
        print(f'Trial #{attempt} | event #{event} | {formed} {way} | intensity {live}' +
              (f' | faded {faded}' if faded is not None else ''))
        print(f'  Input {total}, dispersed {scattered}, bound {bound}, weathered {lost}, studied {used}')
        if substance:
            print(
                f'  {substance} quality {quality} | {units} left, {spent} used, {spoiled} expired | expires {expiry}')
        if organization is not None:
            status = f'held since {since}' if released is None else f'released in {released}'
            print(f'  Custodian: {custodian_name} (organization #{organization}) | '
                  f'{held}/{units} units | {status} ({certainty})')
        elif substance:
            print('  Residue has no institutional custodian; local study may use available units.')
        for person, guess, confidence, gain in db.execute("""SELECT
            z.observer,
            z.perceived,
            z.confidence,
            x.insight
        FROM imprint_signals z
            LEFT JOIN imprint_studies x ON x.observer=z.observer AND x.attempt=z.attempt
            WHERE z.attempt=? ORDER BY z.noticed,z.observer LIMIT 8
        """, (attempt,)):
            print(f'  #{person} perceived {guess} ({confidence})' +
                  (f' | insight {gain}' if gain is not None else ''))


def inspect_custody(db, organization, page=1):
    """Inspect custody.

    Parameters: db, organization, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    held_count, held_units, released_count = db.execute('''SELECT
        sum(released IS NULL),coalesce(sum(CASE WHEN released IS NULL THEN remaining ELSE 0 END),0),
        sum(released IS NOT NULL) FROM trial_residue_custody WHERE organization=?''',
                                                        (organization,)).fetchone()
    rows = db.execute('''SELECT
        c.attempt,
        i.site,
        r.substance,
        r.quality,
        c.units,
        c.remaining,
        c.since,
        c.released,
        r.expires,
        c.certainty,
        s.name
    FROM trial_residue_custody c JOIN terrain_imprints i ON i.attempt=c.attempt
        JOIN trial_residues r ON r.attempt=c.attempt JOIN settlements s ON s.id=i.site
        WHERE c.organization=? ORDER BY c.since DESC,c.attempt DESC LIMIT 16 OFFSET ?''',
                      (organization, (page - 1) * 15)).fetchall()
    if not rows:
        print('No residue custody records on this page.')
    print(f'Residue custody for organization #{organization} | page {page} | '
          f'{held_count or 0} held records/{held_units} units | {released_count or 0} released records')
    for attempt, site, substance, quality, units, remaining, since, released, expires, certainty, settlement in rows[:15]:
        status = f'held since {since}' if released is None else f'released {released}'
        print(f'Trace #{attempt} at settlement #{site} {settlement} | {substance}, quality {quality} | '
              f'{remaining}/{units} remaining | expires {expires} | {status} ({certainty})')
    if len(rows) > 15:
        print(f'More residue custody records: residue-custody {organization} {page+1}')
