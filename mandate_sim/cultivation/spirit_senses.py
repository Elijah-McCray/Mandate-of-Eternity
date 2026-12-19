"""Rare spiritual senses that develop from experience and leave records of what was perceived."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE spirit_senses(
    person INTEGER PRIMARY KEY REFERENCES people(id), sense TEXT NOT NULL,
    awakened INTEGER NOT NULL, last_practiced INTEGER NOT NULL,
    clarity INTEGER NOT NULL CHECK(clarity BETWEEN 0 AND 100),
    origin TEXT NOT NULL
);
CREATE TABLE sense_observations(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES spirit_senses(person), year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id), phenomenon TEXT NOT NULL,
    site INTEGER REFERENCES spirit_sites(id), accuracy INTEGER NOT NULL CHECK(accuracy BETWEEN 0 AND 100),
    UNIQUE(person,year,phenomenon)
);
CREATE INDEX observations_by_site ON sense_observations(site,accuracy);
CREATE INDEX observations_by_person ON sense_observations(person,year DESC);
"""


@dataclass(frozen=True)
class Sense:
    """Sense data and behavior."""
    name: str
    affinity: tuple
    threshold: int
    minimum_qi: int
    phenomenon: str


SENSES = (
    Sense('Vein Sight', (1, 5, 6), 72, 55, 'deep current'),
    Sense('Echo Hearing', (3, 7, 8), 74, 61, 'lingering echo'),
    Sense('Sky Reading', (4, 8, 9), 79, 66, 'sky resonance'),
    Sense('Living Pulse', (2, 3, 5), 69, 50, 'local vitality'),
)
CATALOG = {sense.name: sense for sense in SENSES}


def awaken(world, year):
    """Awaken.

    Parameters: world, year.
    """
    if year < 8:
        return
    db = world.db
    seed = int(world.meta('seed'))
    possibilities = db.execute('''SELECT p.id,p.home,p.root,p.realm,p.comprehension,p.bone,s.qi,
        EXISTS(SELECT 1 FROM bloodline_marks b WHERE b.person=p.id AND b.awakened IS NOT NULL),
        coalesce((SELECT max(q.depth) FROM qi_channels q WHERE q.person=p.id),0)
        FROM people p JOIN settlements s ON s.id=p.home
        WHERE p.death IS NULL AND p.realm>=1 AND p.birth<=?-18 AND p.comprehension>=61
          AND (p.id*7459+?)%41=0 AND s.shortage=0
          AND NOT EXISTS (SELECT 1 FROM spirit_senses x WHERE x.person=p.id)
        ORDER BY p.realm DESC,p.id''', (year, year * 131 + seed % 100003)).fetchall()
    for pid, home, root, realm, learning, bone, qi, inherited, depth in possibilities:
        rng = rng_for(seed, 'spiritual-sense', pid, year)
        focus = learning + inherited * 9 + bone * 7 + depth * 3 + rng.randint(-12, 9)
        eligible = [sense for sense in SENSES if sense.minimum_qi <= qi and focus >= sense.threshold and
                    (root in sense.affinity or inherited or depth >= 3)]
        if not eligible or rng.randrange(100) >= min(44, realm * 7 + depth * 4 + bone * 5):
            continue
        sense = max(eligible, key=lambda entry: (entry.threshold, entry.name))
        origin = 'bloodline' if inherited else 'channel practice' if depth else 'spontaneous perception'
        clarity = min(70, 22 + focus // 6 + realm * 3)
        db.execute('INSERT INTO spirit_senses VALUES(?,?,?,?,?,?)',
                   (pid, sense.name, year, year, clarity, origin))
        record(db, year, 'spirit_sense_awakened', pid,
               f'Awakened {sense.name} in settlement #{home}')


def explore(world, year):
    """Explore.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    towns = {}
    observers = db.execute('''SELECT
        a.person,
        a.sense,
        a.clarity,
        p.home,
        p.comprehension,
        s.qi
    FROM spirit_senses a JOIN people p ON p.id=a.person JOIN settlements s ON s.id=p.home
        WHERE p.death IS NULL AND a.awakened<? AND a.last_practiced<=?-2 AND s.shortage=0
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY p.home,a.clarity DESC,p.id''', (year, year)).fetchall()
    for pid, name, clarity, home, learning, qi in observers:
        opportunities = towns.get(home, 0)
        if opportunities >= 4:
            continue
        towns[home] = opportunities + 1
        sense = CATALOG[name]
        rng = rng_for(seed, 'sense-observation', pid, year)
        deviation = rng.randint(-15, 14)
        quality = min(100, max(18, clarity + learning // 9 + qi // 11 + deviation))
        site = db.execute('''SELECT id FROM spirit_sites WHERE home=? AND discovered<?
            ORDER BY danger DESC,richness DESC,id LIMIT 1''', (home, year)).fetchone()
        target = site[0] if site and quality >= 45 and name != 'Living Pulse' else None
        observation = db.execute('''INSERT INTO sense_observations(person,year,settlement,phenomenon,site,accuracy)
            VALUES(?,?,?,?,?,?)''', (pid, year, home, sense.phenomenon, target, quality)).lastrowid
        gain = max(1, min(6, quality // 18))
        db.execute('UPDATE spirit_senses SET clarity=min(100,clarity+?),last_practiced=? WHERE person=?',
                   (gain, year, pid))
        if target and quality >= 70:
            record(db, year, 'spirit_site_observed', pid,
                   f'Observation #{observation} located {sense.phenomenon} at spirit site #{target}')


def expedition_clues(db, site, year):
    """Expedition clues.

    Parameters: db, site, year.
    """
    best = db.execute('''SELECT coalesce(max(accuracy),0) FROM sense_observations WHERE site=? AND year>=? AND year<?''',
                      (site, year - 6, year)).fetchone()[0]
    return max(0, (best - 50) // 6)


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    awaken(world, year)
    explore(world, year)


def inspect(db, person):
    """Inspect.

    Parameters: db, person.
    """
    sense = db.execute('SELECT sense,awakened,last_practiced,clarity,origin FROM spirit_senses WHERE person=?',
                       (person,)).fetchone()
    if sense is None:
        print('No awakened spiritual sense is recorded.')
        return
    name, awakened, trained, clarity, origin = sense
    print(f'{name} | awakened {awakened} | last practiced {trained} | clarity {clarity} | {origin}')
    for year, place, kind, site, accuracy in db.execute('''SELECT
        year,
        settlement,
        phenomenon,
        site,
        accuracy
    FROM sense_observations WHERE person=? ORDER BY year DESC,id DESC LIMIT 20''', (person,)):
        print(f'  Year {year} | settlement #{place} | {kind} | accuracy {accuracy}' +
              (f' | spirit site #{site}' if site is not None else ''))
