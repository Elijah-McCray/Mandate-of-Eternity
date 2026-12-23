"""Dao insights, sustained seclusion, and personal domains."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.runtime import reservations, scheduler
from mandate_sim.cultivation import retreats
from mandate_sim.world.rules import get


SCHEMA = """
CREATE TABLE dao_insights(
    person INTEGER NOT NULL REFERENCES people(id), way TEXT NOT NULL,
    first_year INTEGER NOT NULL, last_year INTEGER NOT NULL,
    understanding INTEGER NOT NULL CHECK(understanding BETWEEN 0 AND 100),
    PRIMARY KEY(person,way)
);
CREATE TABLE secluded_studies(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), way TEXT NOT NULL,
    began INTEGER NOT NULL, finish INTEGER NOT NULL, remaining INTEGER NOT NULL CHECK(remaining>=0),
    ended INTEGER, outcome TEXT CHECK(outcome IN ('insight','stalled','interrupted')),
    CHECK((ended IS NULL AND outcome IS NULL) OR (ended IS NOT NULL AND outcome IS NOT NULL))
);
CREATE UNIQUE INDEX current_seclusion ON secluded_studies(person) WHERE ended IS NULL;
CREATE INDEX secluded_studies_due ON secluded_studies(finish,id) WHERE ended IS NULL;
CREATE TABLE dao_domains(
    person INTEGER PRIMARY KEY REFERENCES people(id), way TEXT NOT NULL, realized INTEGER NOT NULL,
    depth INTEGER NOT NULL CHECK(depth BETWEEN 1 AND 3), last_strengthened INTEGER NOT NULL,
    FOREIGN KEY(person,way) REFERENCES dao_insights(person,way)
);
"""


@dataclass(frozen=True)
class Way:
    """Way data and behavior."""
    name: str
    affinity: tuple
    terrain: tuple
    threshold: int


WAYS = (
    Way('Renewal', (2, 5), ('forest', 'wetland'), 61),
    Way('Resonance', (1, 6), ('highland', 'grassland'), 68),
    Way('Stillness', (3, 7), ('river valley', 'wetland'), 64),
    Way('Transformation', (4, 8, 9), ('highland', 'forest'), 72),
)

CATALOG = {way.name: way for way in WAYS}


def opportunity(db, year, seed):
    """Opportunity.

    Parameters: db, year, seed.
    """
    participants = db.execute('''SELECT p.id,p.home,p.realm,p.root,p.comprehension,s.terrain,s.qi,
        coalesce((SELECT max(k.mastery) FROM knowledge k WHERE k.person=p.id),0)
        FROM people p JOIN settlements s ON s.id=p.home
        WHERE p.death IS NULL AND p.realm BETWEEN 1 AND 10 AND ?-p.birth>=21 AND p.comprehension>=65
          AND s.shortage=0 AND (p.id*4877+?)%29=0
          AND NOT EXISTS(SELECT 1 FROM path_seals z WHERE z.person=p.id AND z.ended IS NULL)
          AND NOT EXISTS (SELECT 1 FROM work_orders w WHERE w.actor=p.id
              AND w.slot='inner practice' AND w.status='active')
          AND NOT EXISTS (SELECT 1 FROM secluded_studies d WHERE d.person=p.id AND (d.ended IS NULL OR d.ended>=?-5))
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM councils c WHERE c.leader=p.id) ORDER BY p.id''',
                              (year, seed % 100003 + year * 793, year)).fetchall()
    for pid, home, realm, root, skill, terrain, qi, mastery in participants:
        if not reservations.available(db, pid, 'inner practice'):
            continue
        if not retreats.vacancy(db, home, year) or (mastery < 35 and realm < 2):
            continue
        rng = rng_for(seed, 'dao-seclusion', pid, year)
        options = []
        prior = dict(db.execute('SELECT way,understanding FROM dao_insights WHERE person=?', (pid,)))
        for way in WAYS:
            resonance = (24 if root in way.affinity else 0) + (12 if terrain in way.terrain else 0)
            score = resonance + prior.get(way.name, 0) // 2 + \
                skill // 5 + qi // 7 + rng.randrange(15)
            options.append((score, way))
        alignment, way = max(options, key=lambda item: item[0])
        if alignment < 34:
            continue
        duration = 2 + int(realm >= 2) + int(realm >= 3)
        if realm >= 3 and mastery >= 60 and db.execute("""SELECT 1 FROM memberships m
                JOIN organizations o ON o.id=m.organization JOIN people p ON p.id=m.person
                WHERE p.id=? AND o.kind='sect' AND o.home=? AND o.dissolved IS NULL
                AND p.birth+p.lifespan-?>?""", (pid, home, year, get(db, 'long-retreat-years') + 5)).fetchone():
            duration = get(db, 'long-retreat-years')
        food = duration + realm
        db.execute('SAVEPOINT begin_seclusion')
        if not db.execute('UPDATE settlements SET food=food-? WHERE id=? AND food>=?',
                          (food, home, food)).rowcount:
            db.execute('ROLLBACK TO begin_seclusion')
            db.execute('RELEASE begin_seclusion')
            continue
        study = db.execute('''INSERT INTO secluded_studies(person,settlement,way,began,finish,remaining)
            VALUES(?,?,?,?,?,?)''', (pid, home, way.name, year, year + duration, duration)).lastrowid
        if not reservations.acquire(db, pid, 'inner practice', 'seclusion', study, way.name,
                                    scheduler.year_tick(year), scheduler.year_tick(year + duration)):
            db.execute('ROLLBACK TO begin_seclusion')
            db.execute('RELEASE begin_seclusion')
            continue
        retreats.book(db, study, pid, home, year, duration, food, realm)
        db.execute('RELEASE begin_seclusion')
        record(db, year, 'dao_seclusion', pid, f'Began secluded study #{study} of {way.name}')


def resolve(world, year):
    """Resolve.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    rows = db.execute('''SELECT
        d.id,
        d.person,
        d.settlement,
        d.way,
        d.finish,
        d.remaining,
        p.home,
        p.death,
        p.comprehension,
        p.aptitude,
        p.realm,
        p.root,
        s.qi,
        s.shortage,
        s.terrain
    FROM secluded_studies d JOIN people p ON p.id=d.person JOIN settlements s ON s.id=d.settlement
        WHERE d.ended IS NULL ORDER BY d.id''').fetchall()
    for sid, pid, town, name, finish, remaining, home, death, skill, aptitude, realm, root, qi, shortage, terrain in rows:
        if death is not None or home != town or shortage or db.execute(
                'SELECT 1 FROM illness_episodes WHERE person=? AND resolved IS NULL', (pid,)).fetchone():
            close(db, year, sid, pid, name, 'interrupted', 'participant or site unavailable')
            continue
        status = retreats.apply(db, sid, pid, year)
        if status == 'resting':
            continue
        if status not in ('supplied', 'legacy commitment'):
            close(db, year, sid, pid, name, 'interrupted', status)
            continue
        if year < finish and remaining > 1:
            db.execute('UPDATE secluded_studies SET remaining=remaining-1 WHERE id=?', (sid,))
            continue
        way = CATALOG[name]
        rng = rng_for(seed, 'dao-insight', sid, pid, year)
        resonance = (15 if root in way.affinity else 0) + (10 if terrain in way.terrain else 0)
        roll = skill // 3 + aptitude // 6 + qi // 7 + 15 * realm + resonance + rng.randint(-20, 18)
        if roll < way.threshold:
            close(db, year, sid, pid, name, 'stalled')
            continue
        growth = max(5, min(30, (roll - way.threshold) // 3 + 8))
        db.execute('''INSERT INTO dao_insights VALUES(?,?,?,?,?) ON CONFLICT(person,way) DO UPDATE SET
            understanding=min(100,dao_insights.understanding+excluded.understanding),last_year=excluded.last_year''',
                   (pid, name, year, year, growth))
        close(db, year, sid, pid, name, 'insight')


def close(db, year, sid, pid, name, outcome, reason=None):
    """Close.

    Parameters: db, year, sid, pid, name, outcome, reason.
    """
    db.execute('UPDATE secluded_studies SET ended=?,outcome=?,remaining=0 WHERE id=?',
               (year, outcome, sid))
    reservations.release(db, pid, 'inner practice', 'seclusion',
                         sid, scheduler.year_tick(year), outcome)
    retreats.close(db, sid, pid, year, reason or outcome)
    record(db, year, 'dao_' + outcome, pid, f'Seclusion #{sid} for {name} ended with {outcome}')


def domains(db, year):
    """Domains.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT
        i.person,
        i.way,
        i.understanding,
        p.realm,
        d.way,
        d.depth
    FROM dao_insights i JOIN people p ON p.id=i.person
        LEFT JOIN dao_domains d ON d.person=p.id WHERE i.understanding>=56 AND p.realm>=2 AND p.death IS NULL
        ORDER BY i.person,i.understanding DESC,i.way''').fetchall()
    used = set()
    for pid, name, knowledge, realm, prior, depth in candidates:
        if pid in used or (prior is not None and prior != name):
            continue
        size = 3 if realm >= 4 and knowledge >= 94 else 2 if realm >= 3 and knowledge >= 75 else 1
        if depth is not None and depth >= size:
            continue
        used.add(pid)
        db.execute('''INSERT INTO dao_domains VALUES(?,?,?,?,?) ON CONFLICT(person) DO UPDATE SET
            depth=excluded.depth,last_strengthened=excluded.last_strengthened''', (pid, name, year, size, year))
        record(db, year, 'dao_domain', pid, f'{name} domain reached depth {size}')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    resolve(world, year)
    domains(world.db, year)
    opportunity(world.db, year, int(world.meta('seed')))


def inspect(db, pid):
    """Inspect.

    Parameters: db, pid.
    """
    for name, knowledge, first, last in db.execute('''SELECT
        way,
        understanding,
        first_year,
        last_year
    FROM dao_insights WHERE person=? ORDER BY understanding DESC,way''', (pid,)):
        print(f'{name} | understanding {knowledge}/100 | began {first} | latest insight {last}')
    domain = db.execute(
        'SELECT way,realized,depth FROM dao_domains WHERE person=?', (pid,)).fetchone()
    if domain:
        print(f'Domain of {domain[0]} | realized {domain[1]} | depth {domain[2]}')
    for study, name, began, finish, outcome in db.execute('''SELECT
        id,
        way,
        began,
        finish,
        outcome
    FROM secluded_studies WHERE person=? ORDER BY began DESC,id DESC LIMIT 8''', (pid,)):
        print(
            f'Seclusion #{study} | {name} | began {began} | {outcome or f"planned until {finish}"}')
