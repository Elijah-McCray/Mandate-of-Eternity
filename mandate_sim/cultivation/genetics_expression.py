"""Innate aptitude traits, environmental expression, and stability tracking.

Implements Section 041 of the Mandate of Eternity specification:
- Models per-person aptitude vectors: elemental affinity, meridian elasticity,
  comprehension rate, and constitutional stability.
- Tracks how innate traits express (latent -> awakening -> expressed -> strained)
  under local qi richness, flowing `spirit_springs`, and `body_tempering_regimens`.
- Stores immutable awakening logs so observers can distinguish birth traits
  from acquired cultivation development.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE aptitude_profiles(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    recorded_year INTEGER NOT NULL,
    affinity TEXT NOT NULL CHECK(affinity IN ('wood','fire','earth','metal','water','balanced')),
    elasticity INTEGER NOT NULL CHECK(elasticity BETWEEN 10 AND 100),
    comprehension INTEGER NOT NULL CHECK(comprehension BETWEEN 10 AND 100),
    constitution INTEGER NOT NULL CHECK(constitution BETWEEN 10 AND 100),
    expression INTEGER NOT NULL DEFAULT 15 CHECK(expression BETWEEN 0 AND 100),
    stage TEXT NOT NULL CHECK(stage IN ('latent','awakening','expressed','strained'))
);
CREATE TABLE aptitude_events(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    event_kind TEXT NOT NULL CHECK(event_kind IN ('profiled','awakened','refined','strained')),
    delta INTEGER NOT NULL,
    note TEXT NOT NULL
);
CREATE INDEX apt_by_stage ON aptitude_profiles(stage,expression DESC);
CREATE INDEX apt_events_by_person ON aptitude_events(person,year DESC,id DESC);
CREATE TABLE spiritual_roots(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    recorded_year INTEGER NOT NULL,
    grade TEXT NOT NULL CHECK(grade IN ('common','good','rare','exceptional','heaven')),
    primary_affinity TEXT NOT NULL CHECK(primary_affinity IN ('wood','fire','earth','metal','water','balanced')),
    secondary_affinity TEXT CHECK(secondary_affinity IN ('wood','fire','earth','metal','water','balanced')),
    intake INTEGER NOT NULL CHECK(intake BETWEEN 0 AND 100),
    capacity INTEGER NOT NULL CHECK(capacity BETWEEN 0 AND 100),
    latent_channel TEXT CHECK(latent_channel IN ('wind','lightning','ice','shadow','space')),
    origin TEXT NOT NULL CHECK(origin IN ('inherited','baseline','mutation','artificial')),
    mother_source INTEGER REFERENCES people(id),
    father_source INTEGER REFERENCES people(id),
    CHECK(secondary_affinity IS NULL OR secondary_affinity<>primary_affinity)
);
CREATE INDEX roots_by_grade ON spiritual_roots(grade,intake DESC,person);
CREATE TABLE root_observations(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    observer INTEGER REFERENCES people(id), site INTEGER REFERENCES settlements(id),
    year INTEGER NOT NULL, method TEXT NOT NULL CHECK(method IN ('basic_screen','spiritual_sense','artifact_assay')),
    estimated_grade TEXT NOT NULL, estimated_affinity TEXT NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    cost INTEGER NOT NULL DEFAULT 0 CHECK(cost>=0),
    note TEXT NOT NULL
);
CREATE INDEX root_obs_by_person ON root_observations(person,year DESC,id DESC);
CREATE TABLE root_mutations(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    prior_intake INTEGER NOT NULL, resulting_intake INTEGER NOT NULL,
    trigger TEXT NOT NULL CHECK(trigger IN ('qi_exposure','bloodline_resonance','meridian_research')),
    source_site INTEGER REFERENCES settlements(id), note TEXT NOT NULL,
    UNIQUE(person,year)
);
"""

AFFINITIES = ('wood', 'fire', 'earth', 'metal', 'water', 'balanced')
ROOT_GRADES = (('common', 0), ('good', 40), ('rare', 58), ('exceptional', 76), ('heaven', 91))
LATENT_CHANNELS = ('wind', 'lightning', 'ice', 'shadow', 'space')
LEGACY_CHANNELS = (None, 'metal', 'wood', 'water', 'fire', 'earth', 'lightning', 'ice', 'wind', 'space')

# Disclosure extends an observation, not the underlying biological truth.
OBSERVATION_ACCESS_SCHEMA = """
CREATE TABLE root_observation_access(
    observation INTEGER PRIMARY KEY REFERENCES root_observations(id),
    disclosed INTEGER NOT NULL CHECK(disclosed IN (0,1)),
    instrument_quality INTEGER NOT NULL CHECK(instrument_quality BETWEEN 1 AND 100)
);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _environment_boost(db, person, settlement):
    row = db.execute('SELECT qi FROM settlements WHERE id=?', (settlement,)).fetchone()
    qi = row[0] if row else 30
    boost = 3 if qi >= 60 else (1 if qi >= 40 else 0)
    if _has_table(db, 'spirit_springs'):
        sp = db.execute(
            "SELECT 1 FROM spirit_springs WHERE settlement=? AND status='flowing' LIMIT 1",
            (settlement,),
        ).fetchone()
        if sp:
            boost += 2
    if _has_table(db, 'body_tempering_regimens'):
        bt = db.execute(
            "SELECT status,strain FROM body_tempering_regimens WHERE person=?",
            (person,),
        ).fetchone()
        if bt and bt[0] == 'completed':
            boost += 3
        elif bt and bt[1] >= 70:
            boost -= 3
    return boost


def _root_grade(intake, capacity):
    """Return the conservative grade supported by two independent root measures."""
    score = min(intake, capacity)
    return max((name for name, floor in ROOT_GRADES if score >= floor),
               key=lambda name: next(floor for label, floor in ROOT_GRADES if label == name))


def root_compatibility(db, person, affinity):
    """Return actual intake compatibility for an affinity, or zero without a root."""
    row = db.execute('''SELECT r.primary_affinity,r.secondary_affinity,r.intake,r.capacity,r.latent_channel,p.root
                        FROM spiritual_roots r JOIN people p ON p.id=r.person WHERE r.person=?''', (person,)).fetchone()
    if not row:
        return 0
    primary, secondary, intake, capacity, latent, legacy = row
    if not legacy:
        return 0
    base = min(intake, capacity)
    if affinity == primary or affinity == latent or primary == 'balanced':
        return base
    if affinity == secondary:
        return base * 70 // 100
    return base * 25 // 100


def root_capability(db, person):
    """Conventional legacy roots and actual alternative path enrollment are distinct."""
    row = db.execute('''SELECT p.root,r.intake,r.capacity FROM people p
                        LEFT JOIN spiritual_roots r ON r.person=p.id WHERE p.id=? AND p.death IS NULL''', (person,)).fetchone()
    if row is None:
        return False
    if row[0] and (row[1] is None or min(row[1], row[2]) > 0):
        return True
    return db.execute('SELECT 1 FROM path_practitioners WHERE person=?', (person,)).fetchone() is not None


def assess_profile(db, person, year=None, known=False):
    """Return observer truth or disclosed observations; never substitute one for the other."""
    identity = db.execute('SELECT birth,death,realm,root,home FROM people WHERE id=?', (person,)).fetchone()
    if identity is None:
        return None
    if year is None:
        year = int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
    if known:
        observed = db.execute('''SELECT o.estimated_grade,o.estimated_affinity,o.confidence,o.year
                                 FROM root_observations o LEFT JOIN root_observation_access a ON a.observation=o.id
                                 WHERE o.person=? AND o.year<=? AND coalesce(a.disclosed,1)=1
                                 ORDER BY o.year DESC,o.id DESC LIMIT 1''', (person, year)).fetchone()
        return {'person': person, 'root': dict(zip(('grade','affinity','confidence','year'), observed))
                if observed else {'grade': 'unverified', 'confidence': 0}}
    birth, death, realm, legacy, home = identity
    root = db.execute('''SELECT grade,primary_affinity,secondary_affinity,intake,capacity,latent_channel,origin
                         FROM spiritual_roots WHERE person=?''', (person,)).fetchone()
    aptitude = db.execute('SELECT elasticity,comprehension,constitution,expression,stage FROM aptitude_profiles WHERE person=?', (person,)).fetchone()
    path = db.execute('SELECT path,stage,practice FROM path_practitioners WHERE person=?', (person,)).fetchone()
    truth = dict(zip(('grade','affinity','secondary','intake','capacity','latent','origin'), root)) if root else {
        'grade': 'unprofiled' if legacy else 'absent', 'affinity': LEGACY_CHANNELS[legacy]}
    if not legacy:
        truth.update(grade='absent', affinity=None, secondary=None, intake=0, capacity=0, latent=None)
    return {'person': person, 'age': min(death, year) - birth if death is not None else year - birth,
            'realm': realm, 'home': home, 'living': death is None,
            'root': truth,
            'aptitude': dict(zip(('elasticity','comprehension','constitution','expression','stage'), aptitude)) if aptitude else None,
            'alternative_path': dict(zip(('path','stage','practice'), path)) if path else None}


def test_root(db, person, year, tester=None, settlement=None, instrument_quality=50, disclose=True):
    """Create an actual paid or basic assessment on the canonical root record."""
    row = db.execute('SELECT home FROM people WHERE id=? AND death IS NULL', (person,)).fetchone()
    if row is None:
        return None
    site = row[0] if settlement is None else settlement
    if site != row[0]:
        raise ValueError('Root testing requires the subject to be at the testing site')
    quality = max(1, min(100, int(instrument_quality)))
    if db.execute('SELECT 1 FROM spiritual_roots WHERE person=?', (person,)).fetchone() is None:
        seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
        _create_root(db, person, site, year, seed, screen=False)
    method = 'artifact_assay' if quality >= 85 else ('spiritual_sense' if quality >= 65 else 'basic_screen')
    result = screen_root(db, person, tester, site, year, method, disclose=disclose, instrument_quality=quality)
    if result is None:
        return None
    return dict(zip(('grade','affinity','confidence'), result))


def estimate_cultivation(db, person, technique, site, duration, known=True):
    """Read-only, uncertainty-bearing estimate based on knowledge and local Qi."""
    profile = assess_profile(db, person, known=known)
    qi = db.execute('SELECT qi FROM settlements WHERE id=?', (site,)).fetchone()
    method = db.execute('''SELECT t.affinity,t.difficulty,t.power,k.mastery FROM techniques t
                           JOIN knowledge k ON k.technique=t.id WHERE t.id=? AND k.person=?''', (technique, person)).fetchone() if technique else None
    if profile is None or qi is None or (technique is not None and method is None):
        return {'eligible': False, 'expected_progress': 0, 'uncertainty': 100, 'reason': 'missing subject, site, or learned method'}
    root = profile['root']
    if known:
        confidence = root.get('confidence', 0)
        grade = root.get('grade')
        intake = next((min(100, floor + 10) for label, floor in ROOT_GRADES if label == grade), 0)
        eligible = bool(intake or (method and method[0] == 0))
        uncertainty = max(10, 100 - confidence)
    else:
        intake = root.get('intake', 40 if root.get('affinity') else 0)
        eligible = root_capability(db, person) or bool(method and method[0] == 0)
        uncertainty = 20
    days = max(0, min(365, int(duration)))
    potential = intake + qi[0] // 2 + (method[2] + method[3] // 4 - method[1] // 2 if method else 0)
    return {'eligible': eligible, 'expected_progress': max(0, potential) * days // 100 if eligible else 0,
            'uncertainty': uncertainty, 'site_qi': qi[0], 'duration': days, 'reason': 'estimate, not guaranteed progression'}


def screen_root(db, person, observer, site, year, method='basic_screen', *, disclose=True, instrument_quality=None):
    """Record a bounded, noisy screening observation rather than reveal hidden truth.

    Artifact assays cost local treasury when available; failed funding records no assay.
    """
    actual = db.execute('''SELECT r.grade,r.primary_affinity,r.intake,r.capacity,p.root
                           FROM spiritual_roots r JOIN people p ON p.id=r.person WHERE r.person=?''', (person,)).fetchone()
    if not actual:
        return None
    grade, affinity, intake, capacity, legacy = actual
    costs = {'basic_screen': 0, 'spiritual_sense': 1, 'artifact_assay': 4}
    if method not in costs:
        raise ValueError('unknown root screening method')
    cost = costs[method]
    if cost:
        treasury = db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?', (site,)).fetchone()
        if not treasury or treasury[0] < cost:
            return None
        if not db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?', (cost, site, cost)).rowcount:
            return None
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    rng = rng_for(seed, 'root-screen', person, observer or 0, year, method)
    accuracy = {'basic_screen': 45, 'spiritual_sense': 72, 'artifact_assay': 90}[method]
    if instrument_quality is not None:
        accuracy = min(99, max(5, (accuracy + instrument_quality) // 2))
    actual_score = min(intake, capacity)
    noise = rng.randrange(31) - 15
    estimated_score = max(0, min(100, actual_score + noise * (100 - accuracy) // 55))
    estimate = _root_grade(estimated_score, estimated_score) if legacy else 'absent'
    guessed_affinity = (affinity if rng.randrange(100) < accuracy else AFFINITIES[rng.randrange(len(AFFINITIES))]) if legacy else 'none'
    observation = db.execute('''INSERT INTO root_observations
        (person,observer,site,year,method,estimated_grade,estimated_affinity,confidence,cost,note)
        VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (person, observer, site, year, method, estimate, guessed_affinity, accuracy, cost,
         'screening estimate; true root remains independently recorded')).lastrowid
    db.execute('INSERT INTO root_observation_access VALUES(?,?,?)',
               (observation, int(bool(disclose)), instrument_quality if instrument_quality is not None else accuracy))
    return estimate, guessed_affinity, accuracy


def _create_root(db, pid, site, year, seed, *, screen=True):
    """Create one root from recorded parents when possible; never infer missing parents."""
    parent_ids = db.execute('SELECT mother,father,root FROM people WHERE id=?', (pid,)).fetchone()
    if parent_ids is None:
        return
    mother, father, legacy = parent_ids
    parents = db.execute('''SELECT person,primary_affinity,secondary_affinity,intake,capacity
                            FROM spiritual_roots WHERE person IN (?,?) AND intake>0 AND capacity>0 ORDER BY person''',
                         (mother or -1, father or -1)).fetchall()
    rng = rng_for(seed, 'spiritual-root', pid, year)
    if parents:
        choices = [value for row in parents for value in row[1:3] if value]
        primary = choices[rng.randrange(len(choices))]
        inherited_intake = sum(row[3] for row in parents) // len(parents)
        inherited_capacity = sum(row[4] for row in parents) // len(parents)
        intake = max(5, min(100, inherited_intake + rng.randrange(21) - 10))
        capacity = max(5, min(100, inherited_capacity + rng.randrange(21) - 10))
        origin = 'inherited'
    else:
        primary, intake, capacity, origin = (AFFINITIES[rng.randrange(len(AFFINITIES))],
                                             18 + rng.randrange(55), 18 + rng.randrange(55), 'baseline')
    secondary = None
    if rng.randrange(100) < 24:
        options = tuple(a for a in AFFINITIES if a != primary)
        secondary = options[rng.randrange(len(options))]
    latent = LATENT_CHANNELS[rng.randrange(len(LATENT_CHANNELS))] if rng.randrange(100) < 4 else None
    # The existing numeric root controls conventional cultivation; the richer
    # record must describe it consistently rather than granting new roots.
    if not legacy:
        intake = capacity = 0
        primary, secondary, latent = 'balanced', None, None
    elif legacy < len(LEGACY_CHANNELS):
        legacy_channel = LEGACY_CHANNELS[legacy]
        if legacy_channel in AFFINITIES:
            if primary != legacy_channel and secondary != primary:
                secondary = primary
            primary = legacy_channel
            if secondary == primary:
                secondary = None
        else:
            latent = legacy_channel
    db.execute('''INSERT OR IGNORE INTO spiritual_roots
        (person,recorded_year,grade,primary_affinity,secondary_affinity,intake,capacity,latent_channel,
         origin,mother_source,father_source) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
        (pid, year, _root_grade(intake, capacity), primary, secondary, intake, capacity, latent,
         origin, mother if mother in [r[0] for r in parents] else None,
         father if father in [r[0] for r in parents] else None))
    if screen:
        screen_root(db, pid, None, site, year, 'basic_screen')


def _mutate_roots(db, year, seed):
    """Rarely transform a recorded root only under strong local Qi and strain evidence."""
    rows = db.execute('''SELECT r.person,p.home,r.intake,r.capacity,r.primary_affinity,a.expression
                         FROM spiritual_roots r JOIN people p ON p.id=r.person
                         JOIN aptitude_profiles a ON a.person=p.id
                         JOIN settlements s ON s.id=p.home
                         WHERE p.death IS NULL AND p.root>0 AND s.qi>=75 AND a.expression>=75
                           AND NOT EXISTS (SELECT 1 FROM root_mutations m WHERE m.person=r.person)
                         ORDER BY r.person''')
    for pid, site, intake, capacity, affinity, expression in rows:
        rng = rng_for(seed, 'root-mutation', pid, year)
        if rng.randrange(1000) >= 8 + expression // 20:
            continue
        gain = 2 + rng.randrange(6)
        new_intake = min(100, intake + gain)
        db.execute('UPDATE spiritual_roots SET intake=?,grade=?,origin=? WHERE person=?',
                   (new_intake, _root_grade(new_intake, capacity), 'mutation', pid))
        db.execute('''INSERT INTO root_mutations(person,year,prior_intake,resulting_intake,trigger,source_site,note)
                      VALUES(?,?,?,?,?,?,?)''',
                   (pid, year, intake, new_intake, 'qi_exposure', site,
                    f'{affinity} root changed after sustained high-Qi expression'))


def step_genetics(db, year, seed):
    """Profile residents in population-scaled batches and update every tracked living profile."""
    living = db.execute('SELECT count(*) FROM people WHERE death IS NULL').fetchone()[0]
    # Small worlds receive full coverage immediately; larger ones incrementally
    # backfill their initial cohorts, rather than permanently sampling 14 IDs.
    quota = living if living <= 2000 else max(2000, (living+19)//20)
    new_people = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL
             AND NOT EXISTS (SELECT 1 FROM aptitude_profiles a WHERE a.person=people.id)
           ORDER BY id LIMIT ?''', (quota,)
    ).fetchall()
    for pid, site, realm in new_people:
        rng = rng_for(seed, 'apt-profile', pid, year)
        aff = AFFINITIES[rng.randrange(len(AFFINITIES))]
        elast = 32 + rng.randrange(52)
        comp = 30 + rng.randrange(54)
        const = 35 + rng.randrange(50)
        expr = min(100, 12 + realm * 14 + rng.randrange(12))
        stage = 'expressed' if expr >= 65 else ('awakening' if expr >= 30 else 'latent')
        db.execute(
            '''INSERT OR IGNORE INTO aptitude_profiles
               (person,recorded_year,affinity,elasticity,comprehension,constitution,expression,stage)
               VALUES(?,?,?,?,?,?,?,?)''',
            (pid, year, aff, elast, comp, const, expr, stage),
        )
        db.execute(
            '''INSERT INTO aptitude_events(person,year,event_kind,delta,note)
               VALUES(?,?,'profiled',?,?)''',
            (pid, year, expr, f'Initial {aff} aptitude recorded at expression {expr}%.'),
        )
        # A biological profile is not proof that every resident was tested.
        _create_root(db, pid, site, year, seed, screen=realm>0 or (pid+year)%20==0)

    for pid, site in db.execute('''SELECT a.person,p.home FROM aptitude_profiles a
            JOIN people p ON p.id=a.person LEFT JOIN spiritual_roots r ON r.person=a.person
            WHERE p.death IS NULL AND r.person IS NULL ORDER BY a.person LIMIT ?''', (quota,)).fetchall():
        _create_root(db, pid, site, year, seed, screen=False)

    rows = db.execute(
        '''SELECT a.person,a.constitution,a.expression,a.stage,
             CASE WHEN coalesce(s.qi,30)>=60 THEN 3 WHEN coalesce(s.qi,30)>=40 THEN 1 ELSE 0 END
             + CASE WHEN EXISTS(SELECT 1 FROM spirit_springs sp WHERE sp.settlement=p.home AND sp.status='flowing') THEN 2 ELSE 0 END
             + CASE WHEN bt.status='completed' THEN 3 WHEN bt.strain>=70 THEN -3 ELSE 0 END
           FROM aptitude_profiles a JOIN people p ON p.id=a.person
           LEFT JOIN settlements s ON s.id=p.home
           LEFT JOIN body_tempering_regimens bt ON bt.person=p.id
           WHERE p.death IS NULL ORDER BY a.person'''
    ).fetchall()
    updates = []
    events = []
    for pid, const, expr, old_stage, boost in rows:
        new_expr = max(0, min(100, expr + boost))
        if boost <= -3 and const < 45:
            new_stage = 'strained'
        elif new_expr >= 68:
            new_stage = 'expressed'
        elif new_expr >= 30:
            new_stage = 'awakening'
        else:
            new_stage = 'latent'
        if new_expr != expr or new_stage != old_stage:
            updates.append((new_expr,new_stage,pid))
        if new_stage != old_stage:
            kind = 'strained' if new_stage == 'strained' else ('awakened' if old_stage == 'latent' else 'refined')
            events.append((pid, year, kind, new_expr - expr, f'Expression transitioned {old_stage}->{new_stage}.'))
    db.executemany('UPDATE aptitude_profiles SET expression=?,stage=? WHERE person=?', updates)
    db.executemany('INSERT INTO aptitude_events(person,year,event_kind,delta,note) VALUES(?,?,?,?,?)', events)
    _mutate_roots(db, year, seed)


def step(world, year):
    if not rules.get(world.db, 'genetics-expression-enabled'):
        return
    step_genetics(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for pid, aff, elast, comp, const, expr, stage, yr in page_rows(
        db,
        '''SELECT person,affinity,elasticity,comprehension,constitution,expression,stage,recorded_year
           FROM aptitude_profiles ORDER BY expression DESC,person''',
        (),
        page,
    ):
        print(
            f'Apt #{pid} {aff} [{stage}] | expr {expr}% '
            f'| el {elast} co {comp} cn {const} | yr {yr}'
        )


def inspect_roots(db, person=None, page=1):
    """Print root facts and the most recent bounded screening evidence."""
    if person is None:
        sql, args = '''SELECT r.person,r.grade,r.primary_affinity,r.secondary_affinity,r.intake,r.capacity,
                              r.latent_channel,r.origin,r.mother_source,r.father_source
                       FROM spiritual_roots r ORDER BY r.intake DESC,r.person''', ()
    else:
        sql, args = '''SELECT r.person,r.grade,r.primary_affinity,r.secondary_affinity,r.intake,r.capacity,
                              r.latent_channel,r.origin,r.mother_source,r.father_source
                       FROM spiritual_roots r WHERE r.person=? ORDER BY r.person''', (person,)
    for pid, grade, primary, secondary, intake, capacity, latent, origin, mother, father in page_rows(db, sql, args, page):
        observed = db.execute('''SELECT method,estimated_grade,estimated_affinity,confidence,year
                                 FROM root_observations WHERE person=? ORDER BY year DESC,id DESC LIMIT 1''',
                              (pid,)).fetchone()
        lineage = ','.join(str(x) for x in (mother, father) if x is not None) or 'unrecorded'
        channels = primary + (f'/{secondary}' if secondary else '') + (f' + latent {latent}' if latent else '')
        note = (f' | observed {observed[0]} {observed[1]} {observed[2]} '
                f'({observed[3]}%, yr {observed[4]})') if observed else ''
        print(f'Root #{pid} {grade} {channels} | intake {intake} cap {capacity} '
              f'| {origin}; parents {lineage}{note}')
