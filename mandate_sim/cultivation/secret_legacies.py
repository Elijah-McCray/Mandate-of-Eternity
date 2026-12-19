"""Prepared legacy caches that must be found and interpreted by a living heir."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.cultivation import compatible, learn
from mandate_sim.society.society import rng_for
from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE TABLE legacy_caches(
    id INTEGER PRIMARY KEY, creator INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), technique INTEGER NOT NULL REFERENCES techniques(id),
    named_heir INTEGER REFERENCES people(id), sealed INTEGER NOT NULL,
    expires INTEGER NOT NULL, difficulty INTEGER NOT NULL CHECK(difficulty BETWEEN 1 AND 100),
    opened INTEGER, finder INTEGER REFERENCES people(id), retired INTEGER,
    CHECK(opened IS NULL OR retired IS NULL)
);
CREATE UNIQUE INDEX living_creator_cache ON legacy_caches(creator) WHERE opened IS NULL AND retired IS NULL;
CREATE INDEX caches_by_technique ON legacy_caches(technique,expires) WHERE opened IS NULL AND retired IS NULL;
CREATE TABLE legacy_clues(
    cache INTEGER NOT NULL REFERENCES legacy_caches(id), person INTEGER NOT NULL REFERENCES people(id),
    recorded INTEGER NOT NULL, channel TEXT NOT NULL, credibility INTEGER NOT NULL CHECK(credibility BETWEEN 0 AND 100),
    PRIMARY KEY(cache,person)
);
CREATE TABLE cache_attempts(
    cache INTEGER NOT NULL REFERENCES legacy_caches(id), person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, reading INTEGER NOT NULL, outcome TEXT NOT NULL CHECK(outcome IN ('opened','incompatible','indecipherable')),
    PRIMARY KEY(cache,person,year)
);
"""


def named_candidate(db, creator, home):
    """Named candidate.

    Parameters: db, creator, home.
    """
    direct = db.execute('''SELECT p.id FROM people p WHERE p.home=? AND p.death IS NULL AND p.id IN (
        SELECT id FROM people WHERE mother=? UNION SELECT id FROM people WHERE father=?)
        ORDER BY p.comprehension+p.aptitude DESC,p.id LIMIT 1''', (home, creator, creator)).fetchone()
    if direct:
        return direct[0]
    pupil = db.execute('''SELECT t.student FROM discipleships t JOIN people p ON p.id=t.student
        WHERE t.mentor=? AND p.death IS NULL AND p.home=? AND (t.result='graduated' OR t.ended IS NULL)
        ORDER BY t.progress DESC,p.id LIMIT 1''', (creator, home)).fetchone()
    return pupil[0] if pupil else None


def seal(db, year):
    """Seal.

    Parameters: db, year.
    """
    owners = db.execute('''SELECT
        p.id,
        p.home,
        k.technique,
        k.mastery,
        t.difficulty
    FROM knowledge k
        JOIN people p ON p.id=k.person JOIN techniques t ON t.id=k.technique
        JOIN settlements s ON s.id=p.home WHERE p.death IS NULL AND p.realm>=2 AND p.birth<=?-65
          AND k.mastery>=82 AND s.shortage=0 AND (p.id+?)%8=0
          AND NOT EXISTS (SELECT 1 FROM legacy_caches c WHERE c.creator=p.id AND c.opened IS NULL AND c.retired IS NULL)
        ORDER BY p.id,k.mastery DESC,k.technique''', (year, year)).fetchall()
    created = set()
    for person, home, technique, mastery, difficulty in owners:
        if person in created or not adjust(db, home, 'paper', -2):
            continue
        created.add(person)
        heir = named_candidate(db, person, home)
        target = min(92, 29 + difficulty // 2 + mastery // 4)
        identity = db.execute('''INSERT INTO legacy_caches(creator,settlement,technique,named_heir,sealed,expires,difficulty)
            VALUES(?,?,?,?,?,?,?)''', (person, home, technique, heir, year, year + 95, target)).lastrowid
        if heir:
            db.execute('INSERT INTO legacy_clues VALUES(?,?,?,\'entrusted message\',88)',
                       (identity, heir, year))
        record(db, year, 'legacy_cache_sealed', person,
               f'Sealed a legacy cache #{identity} near settlement #{home}')


def uncover(db, year, seed):
    """Uncover.

    Parameters: db, year, seed.
    """
    hidden = db.execute('''SELECT
        c.id,
        c.settlement,
        c.creator,
        c.difficulty,
        c.named_heir
    FROM legacy_caches c
        JOIN people p ON p.id=c.creator WHERE c.retired IS NULL AND c.opened IS NULL
          AND c.expires>=? AND p.death IS NOT NULL AND (c.id+?)%4=0
        ORDER BY c.id''', (year, year)).fetchall()
    for identity, home, creator, difficulty, heir in hidden:
        if heir is not None and db.execute('''SELECT 1 FROM people p JOIN legacy_clues l ON l.person=p.id
            WHERE p.id=? AND p.death IS NULL AND p.home=? AND l.cache=? AND NOT EXISTS (
                SELECT 1 FROM cache_attempts x WHERE x.cache=l.cache AND x.person=p.id AND x.outcome='incompatible')
        ''', (heir, home, identity)).fetchone():
            continue
        chances = db.execute('''SELECT p.id,coalesce(z.clarity,0),p.comprehension FROM people p
            LEFT JOIN spirit_senses z ON z.person=p.id
            WHERE p.home=? AND p.death IS NULL AND p.realm>=1 AND p.birth<=?-20
              AND p.comprehension>=68 AND NOT EXISTS (
                SELECT 1 FROM legacy_clues l WHERE l.cache=? AND l.person=p.id)
            ORDER BY coalesce(z.clarity,0)+p.comprehension DESC,p.id LIMIT 4''', (home, year, identity)).fetchall()
        for pid, sense, learning in chances:
            rng = rng_for(seed, 'cache-clue', identity, pid, year)
            quality = min(94, learning // 2 + sense // 3 + rng.randrange(26))
            if quality < max(43, difficulty - 14):
                continue
            channel = 'spiritual observation' if sense else 'local account'
            db.execute('INSERT INTO legacy_clues VALUES(?,?,?,?,?)',
                       (identity, pid, year, channel, quality))
            record(db, year, 'legacy_cache_clue', pid, f'Found a clue to legacy cache #{identity}')
            break


def interpret(db, year, seed):
    """Interpret.

    Parameters: db, year, seed.
    """
    readers = db.execute('''SELECT c.id,c.technique,c.difficulty,c.settlement,l.person,l.credibility,t.affinity,
        p.root,p.physique,p.comprehension,coalesce(a.literacy,0) FROM legacy_clues l
        JOIN legacy_caches c ON c.id=l.cache JOIN people origin ON origin.id=c.creator
        JOIN techniques t ON t.id=c.technique JOIN people p ON p.id=l.person
        LEFT JOIN academic_profiles a ON a.person=p.id
        WHERE c.opened IS NULL AND c.retired IS NULL AND c.expires>=? AND origin.death IS NOT NULL
            AND p.death IS NULL AND p.home=c.settlement AND l.recorded<? AND p.birth<=?-16
            AND NOT EXISTS (SELECT 1 FROM cache_attempts x WHERE x.cache=c.id AND x.person=p.id AND x.year>=?-4)
        ORDER BY c.id,l.credibility DESC,l.person''', (year, year, year, year)).fetchall()
    opened = set()
    for identity, technique, difficulty, home, pid, confidence, affinity, root, physique, learning, literacy in readers:
        if identity in opened:
            continue
        rng = rng_for(seed, 'cache-reading', identity, pid, year)
        score = learning // 2 + literacy // 4 + confidence // 3 + rng.randint(-12, 12)
        suited = compatible(root, physique, affinity)
        result = 'opened' if suited and score >= difficulty else 'indecipherable' if suited else 'incompatible'
        db.execute('INSERT INTO cache_attempts VALUES(?,?,?,?,?)',
                   (identity, pid, year, score, result))
        if result != 'opened':
            continue
        opened.add(identity)
        learned = learn(db, year, pid, technique, mastery=21,
                        source_type='legacy cache', source_id=identity)
        if learned:
            revived = db.execute(
                'UPDATE techniques SET lost_year=NULL WHERE id=? AND lost_year IS NOT NULL', (technique,)).rowcount
            if revived:
                record(db, year, 'technique_rediscovered', pid,
                       f'Restored technique #{technique} from legacy cache #{identity}')
        db.execute('UPDATE legacy_caches SET opened=?,finder=? WHERE id=?', (year, pid, identity))
        record(db, year, 'legacy_cache_opened', pid,
               f'Opened cache #{identity} in settlement #{home}')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    db.execute(
        'UPDATE legacy_caches SET retired=? WHERE opened IS NULL AND retired IS NULL AND expires<?', (year, year))
    seal(db, year)
    uncover(db, year, seed)
    interpret(db, year, seed)


def inspect(db, home=None):
    """Inspect.

    Parameters: db, home.
    """
    for identity, person, sid, technique, sealed, expires, opened, retired in db.execute('''SELECT
        id,
        creator,
        settlement,
        technique,
        sealed,
        expires,
        opened,
        retired
    FROM legacy_caches WHERE (? IS NULL OR settlement=?)
        ORDER BY sealed DESC,id DESC LIMIT 25''', (home, home)):
        print(f'Cache #{identity} | creator #{person} | settlement #{sid} | technique #{technique} | sealed {sealed}' +
              (f' | opened {opened}' if opened is not None else f' | expired {retired}' if retired is not None else f' | sealed through {expires}'))
