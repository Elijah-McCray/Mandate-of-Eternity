"""Persistent ties, optional Dao assimilation and source-linked karmic relations."""

from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get
from mandate_sim.population import mortal_anchors


SCHEMA = """
CREATE TABLE identity_anchors(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    kind TEXT NOT NULL CHECK(kind IN ('companion','household','method','home','teacher')),
    subject INTEGER NOT NULL,
    formed INTEGER NOT NULL,
    last_contact INTEGER NOT NULL,
    strength INTEGER NOT NULL CHECK(strength BETWEEN 0 AND 100),
    ended INTEGER,
    reason TEXT
);
CREATE UNIQUE INDEX living_identity_anchor ON identity_anchors(person,kind,subject) WHERE ended IS NULL;
CREATE INDEX anchor_history ON identity_anchors(person,formed,id);
CREATE TABLE anchor_contacts(
    anchor INTEGER NOT NULL REFERENCES identity_anchors(id),
    year INTEGER NOT NULL,
    change INTEGER NOT NULL,
    meaning TEXT NOT NULL,
    PRIMARY KEY(anchor,year)
);
CREATE TABLE assimilation(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    principle TEXT NOT NULL,
    exposure INTEGER NOT NULL CHECK(exposure>=0),
    stress INTEGER NOT NULL CHECK(stress BETWEEN 0 AND 100),
    adaptation INTEGER NOT NULL CHECK(adaptation BETWEEN 0 AND 100),
    continuity INTEGER NOT NULL CHECK(continuity BETWEEN 0 AND 100),
    reviewed INTEGER NOT NULL
);
CREATE TABLE assimilation_changes(
    person INTEGER NOT NULL REFERENCES assimilation(person),
    year INTEGER NOT NULL,
    exposure INTEGER NOT NULL,
    support INTEGER NOT NULL,
    stress INTEGER NOT NULL,
    continuity INTEGER NOT NULL,
    PRIMARY KEY(person,year)
);
CREATE TABLE karma_edges(
    id INTEGER PRIMARY KEY,
    actor INTEGER NOT NULL REFERENCES people(id),
    other INTEGER NOT NULL REFERENCES people(id),
    origin INTEGER NOT NULL REFERENCES events(id),
    kind TEXT NOT NULL,
    formed INTEGER NOT NULL,
    expires INTEGER NOT NULL,
    weight INTEGER NOT NULL CHECK(weight BETWEEN 1 AND 100),
    settled INTEGER,
    reason TEXT,
    UNIQUE(origin,actor,other,kind),
    CHECK(actor<>other)
);
CREATE INDEX unresolved_karma ON karma_edges(actor,other,expires) WHERE settled IS NULL;
CREATE INDEX karma_ends ON karma_edges(expires) WHERE settled IS NULL;
CREATE TABLE heavenly_signals(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    event INTEGER NOT NULL UNIQUE REFERENCES events(id),
    site INTEGER NOT NULL REFERENCES settlements(id),
    from_year INTEGER NOT NULL,
    expires INTEGER NOT NULL,
    response TEXT NOT NULL,
    magnitude INTEGER NOT NULL,
    witnessed INTEGER
);
CREATE INDEX live_signals ON heavenly_signals(site,expires);
"""


def register(db, person, kind, subject, year, strength):
    """Register.

    Parameters: db, person, kind, subject, year, strength.
    """
    prior = db.execute("""
        SELECT 1 FROM identity_anchors WHERE person=? AND kind=? AND subject=?
        AND (ended IS NULL OR ended>?) LIMIT 1
    """, (person, kind, subject, year - 5)).fetchone()
    if prior:
        return
    anchor = db.execute("""
        INSERT INTO identity_anchors(person,kind,subject,formed,last_contact,strength)
        VALUES(?,?,?,?,?,?)
    """, (person, kind, subject, year, year, strength)).lastrowid
    db.execute('INSERT INTO anchor_contacts VALUES(?,?,?,?)', (anchor, year, strength, 'formed'))


def recruit(db, year):
    """Recruit.

    Parameters: db, year.
    """
    for person, home in db.execute("""SELECT
        p.id,
        p.home
    FROM people p WHERE p.death IS NULL
        AND (p.realm>=2 OR EXISTS(SELECT 1 FROM rebirths b WHERE b.person=p.id AND b.awakened IS NOT NULL))
        AND ((p.id+?)%5=0 OR NOT EXISTS(SELECT 1 FROM identity_anchors WHERE person=p.id))
        ORDER BY p.id
    """, (year,)).fetchall():
        register(db, person, 'home', home, year, 25)
        household = db.execute("""
            SELECT household FROM household_members WHERE person=? AND departed IS NULL
        """, (person,)).fetchone()
        if household:
            register(db, person, 'household', household[0], year, 45)
        companion = db.execute("""SELECT
            r.target,
            r.affection
        FROM relationships r JOIN people p ON p.id=r.target
            WHERE r.actor=? AND r.trust>=55 AND r.affection>=45 AND p.death IS NULL
            ORDER BY r.trust+r.affection DESC,r.target LIMIT 1
        """, (person,)).fetchone()
        if companion:
            register(db, person, 'companion', companion[0], year, min(85, companion[1]))
        mentor = db.execute("""
            SELECT d.mentor FROM discipleships d JOIN people p ON p.id=d.mentor
            WHERE d.student=? AND d.result='graduated' AND p.death IS NULL
            ORDER BY d.ended DESC,d.id LIMIT 1
        """, (person,)).fetchone()
        if mentor:
            register(db, person, 'teacher', mentor[0], year, 40)
        method = db.execute("""SELECT
            technique,
            mastery
        FROM knowledge WHERE person=? AND mastery>=55
            ORDER BY mastery DESC,technique LIMIT 1
        """, (person,)).fetchone()
        if method:
            register(db, person, 'method', method[0], year, method[1] // 2)


def access(db, person, home, kind, subject, year):
    """Access.

    Parameters: db, person, home, kind, subject, year.
    """
    if kind == 'home':
        return (home == subject, False, 'residence')
    if kind == 'household':
        row = db.execute("""SELECT
            h.home,
            h.dissolved,
            m.departed
        FROM households h JOIN household_members m
            ON m.household=h.id WHERE h.id=? AND m.person=?
        """, (subject, person)).fetchone()
        ended = not row or row[1] is not None or row[2] is not None
        return not ended and home == row[0], ended, 'household membership'
    if kind == 'method':
        known = db.execute('SELECT 1 FROM knowledge WHERE person=? AND technique=?',
                           (person, subject)).fetchone()
        practiced = db.execute("""
            SELECT 1 FROM plans WHERE person=? AND target=? AND goal IN ('practice','research','preserve')
            UNION ALL SELECT 1 FROM discipleships WHERE mentor=? AND technique=? AND ended IS NULL
        """, (person, subject, person, subject)).fetchone()
        return bool(known and practiced), not known, 'practice or teaching'
    row = db.execute("""
        SELECT p.home,p.death,coalesce(r.resentment,0),
            EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
        FROM people p LEFT JOIN relationships r ON r.actor=? AND r.target=p.id WHERE p.id=?
    """, (person, subject)).fetchone()
    if not row or row[1] is not None:
        return False, True, 'death of contact'
    if row[2] > 75:
        return False, True, 'estrangement'
    return home == row[0] and not row[3], False, 'local contact'


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    rows = db.execute("""
        SELECT a.id,a.person,a.kind,a.subject,a.strength,p.home,p.death,
            EXISTS(SELECT 1 FROM away_residents WHERE person=a.person),
            EXISTS(SELECT 1 FROM secluded_studies WHERE person=a.person AND ended IS NULL)
        FROM identity_anchors a JOIN people p ON p.id=a.person
        WHERE a.ended IS NULL AND a.formed<? ORDER BY a.id
    """, (year,)).fetchall()
    for anchor, person, kind, subject, strength, home, death, away, isolated in rows:
        active, lost, reason = access(db, person, home, kind, subject, year)
        if death is not None:
            lost, reason = True, 'end of life'
        if away or isolated and kind != 'method':
            active = False
        value = 0 if lost else min(100, strength + 2) if active else max(0, strength - 3)
        if not value and not lost:
            reason = 'prolonged separation'
        db.execute("""
            UPDATE identity_anchors SET strength=?,last_contact=CASE WHEN ? THEN ? ELSE last_contact END,
                ended=CASE WHEN ?=0 THEN ? END,reason=CASE WHEN ?=0 THEN ? END
            WHERE id=?
        """, (value, int(active and not lost), year, value, year, value, reason, anchor))
        if not value or strength // 20 != value // 20:
            db.execute('INSERT INTO anchor_contacts VALUES(?,?,?,?)',
                       (anchor, year, value - strength, reason if active or not value else 'separation'))


def support(db, person):
    """Support.

    Parameters: db, person.
    """
    anchors = db.execute("""
        SELECT coalesce(sum(strength),0) FROM (
            SELECT max(strength) AS strength FROM identity_anchors
            WHERE person=? AND ended IS NULL GROUP BY kind)
    """, (person,)).fetchone()[0]
    return anchors + mortal_anchors.support(db, person)


def assimilate(db, year):
    """Assimilate.

    Parameters: db, year.
    """
    if not get(db, 'dao-assimilation'):
        return
    rows = db.execute("""
        SELECT d.person,d.way,d.depth,i.understanding,i.last_year,d.last_strengthened,
            coalesce(a.exposure,0),coalesce(a.stress,0),coalesce(a.adaptation,0),
            coalesce(a.continuity,100),p.comprehension
        FROM dao_domains d JOIN dao_insights i ON i.person=d.person AND i.way=d.way
        JOIN people p ON p.id=d.person LEFT JOIN assimilation a ON a.person=d.person
        WHERE p.death IS NULL AND (a.reviewed IS NULL OR a.reviewed<?)
        ORDER BY d.person
    """, (year,)).fetchall()
    for person, way, depth, understanding, insight, strengthened, total, stress, adaptation, identity, mind in rows:
        previous = identity
        exposure = depth * 3 * int(insight == year) + depth * 5 * int(strengthened == year)
        if db.execute("""
            SELECT 1 FROM secluded_studies WHERE person=? AND way=? AND ended IS NULL
        """, (person, way)).fetchone():
            exposure += depth * 2
        strength = support(db, person)
        strain = max(0, exposure - adaptation // 15)
        stress = max(0, min(100, stress + strain - 1 - strength // 90))
        if exposure:
            adaptation = min(100, adaptation + 1 + mind // 70)
        drift = max(0, stress - 40) // 8
        recovery = min(3, strength // 60) if stress < 35 else 0
        identity = min(100, max(0, identity + recovery - drift))
        db.execute("""
            INSERT INTO assimilation VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(person) DO UPDATE SET principle=excluded.principle,
                exposure=excluded.exposure,stress=excluded.stress,adaptation=excluded.adaptation,
                continuity=excluded.continuity,reviewed=excluded.reviewed
        """, (person, way, total + exposure, stress, adaptation, identity, year))
        if exposure or previous != identity:
            db.execute('INSERT INTO assimilation_changes VALUES(?,?,?,?,?,?)',
                       (person, year, exposure, strength, stress, identity))
        if previous >= 65 > identity or previous < 65 <= identity:
            record(db, year, 'identity_shift', person,
                   f'{way} integration, continuity {previous} to {identity}')


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    if not get(db, 'dao-assimilation'):
        return
    rows = db.execute("""SELECT
        a.person,
        p.home,
        a.continuity,
        a.stress,
        x.id,
        x.kind,
        x.subject
    FROM assimilation a JOIN people p ON p.id=a.person
        JOIN identity_anchors x ON x.person=p.id AND x.ended IS NULL
        WHERE p.death IS NULL AND (a.continuity<75 OR a.stress>=45)
            AND x.last_contact>=?-1 AND NOT EXISTS(
                SELECT 1 FROM work_orders WHERE actor=p.id AND status='active')
        ORDER BY a.stress DESC,p.id,x.strength DESC,x.id
    """, (year,)).fetchall()
    used = set()
    for person, site, identity, stress, anchor, kind, subject in rows:
        if person in used or not access(db, person, site, kind, subject, year)[0]:
            continue
        tasks.start(db, actor=person, site=site, slot='inner practice',
                    activity='renew anchor', now=scheduler.year_tick(year),
                    duration=scheduler.DAYS_PER_YEAR, context={'anchor': anchor},
                    motive=f'continuity {identity}, integration stress {stress}, renew {kind}')
        used.add(person)


def renew(db, order):
    """Renew.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    anchor = order.context['anchor']
    row = db.execute("""SELECT
        kind,
        subject,
        strength
    FROM identity_anchors
        WHERE id=? AND person=? AND ended IS NULL
    """, (anchor, order.actor)).fetchone()
    if not row or not get(db, 'dao-assimilation') or not access(
            db, order.actor, order.site, row[0], row[1], year)[0]:
        return tasks.Outcome('anchor no longer accessible', 'interrupted', 0)
    db.execute("""
        UPDATE identity_anchors SET strength=min(100,strength+10),last_contact=? WHERE id=?
    """, (year, anchor))
    db.execute("""
        UPDATE assimilation SET stress=max(0,stress-18),continuity=min(100,continuity+?)
        WHERE person=?
    """, (3 + row[2] // 20, order.actor))
    return tasks.Outcome(f'renewed {row[0]} anchor #{anchor}')


def karma(db, year):
    """Karma.

    Parameters: db, year.
    """
    db.execute("""
        UPDATE karma_edges SET settled=?,reason='expired' WHERE settled IS NULL AND expires<=?
    """, (year, year))
    if not get(db, 'karma-law'):
        return
    rows = db.execute("""SELECT
        actor,
        target,
        action,
        event
    FROM decisions
        WHERE year=? AND event IS NOT NULL AND target IS NOT NULL ORDER BY id
    """, (year,)).fetchall()
    for person, other, action, event in rows:
        if action == 'reconcile':
            db.execute("""
                UPDATE karma_edges SET settled=?,reason='reconciliation'
                WHERE settled IS NULL AND kind='betray' AND
                    ((actor=? AND other=?) OR (actor=? AND other=?))
            """, (year, person, other, other, person))
        if action not in ('betray', 'make_agreement'):
            continue
        duration, weight = (30, 18) if action == 'betray' else (8, 4)
        db.execute("""
            INSERT OR IGNORE INTO karma_edges(actor,other,origin,kind,formed,expires,weight)
            VALUES(?,?,?,?,?,?,?)
        """, (person, other, event, action, year, year + duration, weight))
    db.execute("""
        UPDATE karma_edges SET settled=?,reason='end of life' WHERE settled IS NULL
        AND (actor IN (SELECT id FROM people WHERE death=?) OR other IN (SELECT id FROM people WHERE death=?))
    """, (year, year, year))


def resonance(db, person, year):
    """Resonance.

    Parameters: db, person, year.
    """
    if not get(db, 'karma-law'):
        return 0
    row = db.execute("""
        SELECT coalesce(sum(k.weight),0) FROM karma_edges k JOIN people p ON p.id=k.other
        JOIN people a ON a.id=k.actor WHERE k.actor=? AND k.settled IS NULL AND k.expires>?
            AND p.home=a.home AND p.death IS NULL
    """, (person, year)).fetchone()
    return min(8, row[0] // 6)


def recognition(db, year):
    """Recognition.

    Parameters: db, year.
    """
    if not get(db, 'heavenly-signals'):
        return
    for event, person, site, integrity, taint in db.execute("""SELECT
        e.id,
        p.id,
        p.home,
        f.integrity,
        s.pollution
    FROM events e JOIN people p ON p.id=e.person
        JOIN foundation_structures f ON f.person=p.id JOIN field_sources s ON s.site=p.home
        WHERE e.year=? AND e.kind='foundation_established' AND p.realm>=3 AND p.death IS NULL
        ORDER BY e.id
    """, (year,)).fetchall():
        magnitude = min(18, max(0, (integrity - taint) // 6 + resonance(db, person, year)))
        if magnitude:
            db.execute("""
                INSERT OR IGNORE INTO heavenly_signals(person,event,site,from_year,expires,response,magnitude)
                VALUES(?,?,?,?,?,'resonance',?)
            """, (person, event, site, year, year + 3, magnitude))
    for identity, site, magnitude in db.execute("""SELECT
        id,
        site,
        magnitude
    FROM heavenly_signals
        WHERE expires>? AND witnessed IS NULL ORDER BY id
    """, (year,)).fetchall():
        witness = db.execute("""
            SELECT x.person FROM spirit_senses x JOIN people p ON p.id=x.person
            WHERE p.home=? AND p.death IS NULL AND x.clarity+?>=65
                AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
                AND NOT EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL)
                AND NOT EXISTS(SELECT 1 FROM sense_observations
                    WHERE person=p.id AND year=? AND phenomenon='boundary resonance')
            ORDER BY x.clarity DESC,p.id LIMIT 1
        """, (site, magnitude, year)).fetchone()
        if witness:
            db.execute("""
                INSERT INTO sense_observations(person,year,settlement,phenomenon,accuracy)
                VALUES(?,?,?,'boundary resonance',?)
            """, (witness[0], year, site, min(95, 40 + magnitude * 2)))
            db.execute('UPDATE heavenly_signals SET witnessed=? WHERE id=?', (witness[0], identity))


def inspect(db, person, page):
    """Inspect.

    Parameters: db, person, page.
    """
    state = db.execute("""SELECT
        principle,
        exposure,
        stress,
        adaptation,
        continuity
    FROM assimilation WHERE person=?
    """, (person,)).fetchone()
    if state:
        print(
            f'{state[0]} | exposure {state[1]} | stress {state[2]} | adaptation {state[3]} | continuity {state[4]}')
    for identity, kind, subject, year, last, strength, ended, reason in page_rows(db, """
        SELECT id,kind,subject,formed,last_contact,strength,ended,reason FROM identity_anchors
        WHERE person=? ORDER BY formed DESC,id DESC
    """, (person,), page):
        print(f'#{identity} {kind} #{subject} | since {year} | contact {last} | strength {strength}' +
              (f' | ended {ended} {reason}' if ended is not None else ''))


def relations(db, person, page):
    """Relations.

    Parameters: db, person, page.
    """
    for identity, actor, other, kind, origin, formed, expires, weight, end, reason in page_rows(db, """
        SELECT id,actor,other,kind,origin,formed,expires,weight,settled,reason FROM karma_edges
        WHERE actor=? OR other=? ORDER BY formed DESC,id DESC
    """, (person, person), page):
        print(f'#{identity} {kind} #{actor} to #{other} | event #{origin} | weight {weight} | {formed} to {expires}' +
              (f' | settled {end} {reason}' if end is not None else ''))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    maintain(db, year)
    recruit(db, year)
    assimilate(db, year)
    karma(db, year)
    recognition(db, year)
