"""Rebirth links with dormant memories and knowledge from a previous life."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.continuity import support
from mandate_sim.cultivation.cultivation import compatible, learn
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE wandering_echoes(
    previous INTEGER PRIMARY KEY REFERENCES people(id), origin INTEGER NOT NULL REFERENCES settlements(id),
    released INTEGER NOT NULL, fades INTEGER NOT NULL, coherence INTEGER NOT NULL CHECK(coherence BETWEEN 0 AND 100),
    settled INTEGER
);
CREATE TABLE rebirths(
    person INTEGER PRIMARY KEY REFERENCES people(id), previous INTEGER NOT NULL UNIQUE REFERENCES wandering_echoes(previous),
    linked INTEGER NOT NULL, awakened INTEGER, resolved INTEGER,
    confidence INTEGER NOT NULL DEFAULT 0 CHECK(confidence BETWEEN 0 AND 100),
    technique INTEGER REFERENCES techniques(id), CHECK(person<>previous)
);
CREATE INDEX pending_souls ON wandering_echoes(origin,released) WHERE settled IS NULL;
CREATE TABLE recalled_memories(
    person INTEGER NOT NULL REFERENCES rebirths(person), event INTEGER NOT NULL REFERENCES events(id),
    recalled INTEGER NOT NULL, accuracy INTEGER NOT NULL CHECK(accuracy BETWEEN 0 AND 100),
    PRIMARY KEY(person,event)
);
"""


KEPT_EVENTS = ('technique_invented', 'dao_insight', 'breakthrough',
               'sect_elected_leader', 'artifact_forged')


def release(db, year, seed):
    """Release.

    Parameters: db, year, seed.
    """
    qualified = db.execute('''SELECT p.id,p.home,p.realm,p.comprehension,
        coalesce((SELECT max(i.understanding) FROM dao_insights i WHERE i.person=p.id),0)
        FROM people p WHERE p.death=? AND p.home IS NOT NULL AND p.realm>=2
        AND NOT EXISTS (SELECT 1 FROM wandering_echoes w WHERE w.previous=p.id) ORDER BY p.id''', (year,)).fetchall()
    for pid, home, realm, learning, dao in qualified:
        rng = rng_for(seed, 'release-echo', pid, year)
        retained = support(db, pid)
        coherence = min(96, 22 + realm * 10 + learning // 6 + dao // 5 + min(6, retained // 40))
        if rng.randrange(100) >= min(42, coherence // 3):
            continue
        db.execute('INSERT INTO wandering_echoes VALUES(?,?,?,?,?,NULL)',
                   (pid, home, year, year + 10 + realm * 3, coherence))
        record(db, year, 'soul_echo_released', pid,
               f'A coherent echo remained in settlement #{home}')


def attach(db, year, seed):
    """Attach.

    Parameters: db, year, seed.
    """
    echoes = db.execute('''SELECT
        w.previous,
        w.origin,
        w.coherence,
        p.root
    FROM wandering_echoes w
        JOIN people p ON p.id=w.previous WHERE w.settled IS NULL AND w.released<? AND w.fades>=?
        ORDER BY w.coherence DESC,w.released,w.previous LIMIT 150''', (year, year)).fetchall()
    for previous, origin, coherence, old_root in echoes:
        rng = rng_for(seed, 'echo-rebirth', previous, year)
        if rng.randrange(100) >= coherence // 2:
            continue
        child = db.execute('''SELECT p.id FROM people p WHERE p.home=? AND p.death IS NULL AND p.birth=?
          AND NOT EXISTS (SELECT 1 FROM rebirths b WHERE b.person=p.id)
          ORDER BY (p.root=? AND p.root>0) DESC,p.aptitude DESC,p.id LIMIT 1''', (origin, year, old_root)).fetchone()
        if not child:
            continue
        db.execute('INSERT INTO rebirths(person,previous,linked) VALUES(?,?,?)',
                   (child[0], previous, year))
        db.execute('UPDATE wandering_echoes SET settled=? WHERE previous=?', (year, previous))
    db.execute('UPDATE wandering_echoes SET settled=? WHERE settled IS NULL AND fades<?', (year, year))


def restore_method(db, year, person, previous, root, physique, memory):
    """Restore method.

    Parameters: db, year, person, previous, root, physique, memory.
    """
    candidates = db.execute('''SELECT
        k.technique,
        t.affinity,
        k.mastery,
        k.learned
    FROM knowledge k
        JOIN techniques t ON t.id=k.technique WHERE k.person=? AND k.mastery>=45 ORDER BY k.mastery DESC,k.technique LIMIT 9''',
                            (previous,)).fetchall()
    for technique, affinity, mastery, old_year in candidates:
        if not compatible(root, physique, affinity):
            continue
        if learn(db, year, person, technique, mastery=min(45, 14 + memory // 4),
                 source_type='soul echo', source_id=previous):
            revived = db.execute(
                'UPDATE techniques SET lost_year=NULL WHERE id=? AND lost_year IS NOT NULL', (technique,)).rowcount
            if revived:
                record(db, year, 'technique_rediscovered', person,
                       f'Restored technique #{technique} through a past-life memory')
            return technique
    return None


def awaken(db, year, seed, preset):
    """Awaken.

    Parameters: db, year, seed, preset.
    """
    rows = db.execute('''SELECT
        b.person,
        b.previous,
        p.home,
        p.birth,
        p.death,
        p.root,
        p.physique,
        p.comprehension,
        w.coherence,
        s.qi
    FROM rebirths b JOIN people p ON p.id=b.person JOIN wandering_echoes w ON w.previous=b.previous
        JOIN settlements s ON s.id=p.home WHERE b.resolved IS NULL ORDER BY b.person''').fetchall()
    for pid, previous, home, birth, death, root, physique, learning, coherence, qi in rows:
        if death is not None or year - birth > 40:
            db.execute('UPDATE rebirths SET resolved=? WHERE person=?', (year, pid))
            continue
        if year - birth < 13 or (pid + year) % 4:
            continue
        rng = rng_for(seed, 'echo-awakening', pid, previous, year)
        clarity = min(97, max(35, (coherence + learning + qi) // 3 + rng.randrange(-14, 13)))
        if clarity < 58:
            continue
        method = restore_method(db, year, pid, previous, root, physique, clarity)
        db.execute('UPDATE rebirths SET awakened=?,resolved=?,confidence=?,technique=? WHERE person=?',
                   (year, year, clarity, method, pid))
        types = KEPT_EVENTS
        history = db.execute(f'''SELECT id FROM events WHERE person=? AND kind IN ({",".join("?" for _ in types)})
            ORDER BY year DESC,id DESC LIMIT 4''', (previous, *types)).fetchall()
        db.executemany('INSERT INTO recalled_memories VALUES(?,?,?,?)',
                       ((pid, event, year, max(20, clarity - offset * 6)) for offset, (event,) in enumerate(history)))
        # A remembered method supplies knowledge, not a realm or a skipped breakthrough.
        if preset != 'dawn' and (root or physique):
            db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10',
                       (clarity // 8, pid))
        record(db, year, 'past_life_recalled', pid,
               f'Recalled impressions of person #{previous} in settlement #{home}')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    seed = int(world.meta('seed'))
    release(world.db, year, seed)
    attach(world.db, year, seed)
    awaken(world.db, year, seed, world.meta('preset'))


def inspect(db, pid):
    """Inspect.

    Parameters: db, pid.
    """
    person = db.execute('''SELECT
        b.previous,
        b.linked,
        b.awakened,
        b.resolved,
        b.confidence,
        b.technique,
        p.name
    FROM rebirths b JOIN people p ON p.id=b.previous WHERE b.person=?''', (pid,)).fetchone()
    if not person:
        print('No recorded past-life link.')
        return
    previous, linked, awakened, resolved, confidence, technique, name = person
    print(f'Past life #{previous} {name} | linked {linked}' +
          (f' | awakened {awakened} | clarity {confidence} | technique {technique or "none"}' if awakened else
           ' | faded' if resolved else ' | dormant'))
    for year, accuracy, description in db.execute('''SELECT
        m.recalled,
        m.accuracy,
        e.detail
    FROM recalled_memories m
        JOIN events e ON e.id=m.event WHERE m.person=? ORDER BY m.accuracy DESC,m.event''', (pid,)):
        print(f'  Year {year} | {accuracy}% clarity | {description}')
