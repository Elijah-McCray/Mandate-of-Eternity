"""Religious movements, doctrines, adherents, schisms, and faith-law gating.

Implements Sections 028, 059, and 078 of the Mandate of Eternity specification:
- Records explicit `religious_movements` with founders, core doctrine, home
  region, adherent counts, and schism history (`religious_schisms`).
- Keeps belief purely social/cultural unless `faith-law-enabled` is explicitly
  turned on (default `0`), preventing silent supernatural power creep.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE religious_movements(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    founder INTEGER NOT NULL REFERENCES people(id),
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    doctrine TEXT NOT NULL CHECK(doctrine IN ('ancestral','ascetic','harmony','mandate','mercy')),
    adherents INTEGER NOT NULL DEFAULT 1 CHECK(adherents>=0),
    faith_power INTEGER NOT NULL DEFAULT 0 CHECK(faith_power>=0),
    status TEXT NOT NULL CHECK(status IN ('active','fragmented','dormant'))
);
CREATE TABLE religious_schisms(
    id INTEGER PRIMARY KEY,
    parent_movement INTEGER NOT NULL REFERENCES religious_movements(id),
    year INTEGER NOT NULL,
    dispute_topic TEXT NOT NULL,
    departed_adherents INTEGER NOT NULL CHECK(departed_adherents>=0)
);
CREATE INDEX rm_by_status ON religious_movements(status,adherents DESC);
CREATE INDEX rs_by_parent ON religious_schisms(parent_movement,year DESC);
CREATE TABLE religious_affiliations(
    person INTEGER NOT NULL REFERENCES people(id),
    movement INTEGER NOT NULL REFERENCES religious_movements(id),
    joined_year INTEGER NOT NULL, left_year INTEGER,
    commitment INTEGER NOT NULL CHECK(commitment BETWEEN 1 AND 100),
    route TEXT NOT NULL CHECK(route IN ('founder','family','festival','pilgrimage','conversion')),
    PRIMARY KEY(person,movement), CHECK(left_year IS NULL OR left_year>=joined_year)
);
CREATE INDEX religious_affiliations_active ON religious_affiliations(movement,left_year,commitment DESC);
CREATE TABLE religious_practices(
    id INTEGER PRIMARY KEY, movement INTEGER NOT NULL REFERENCES religious_movements(id),
    participant INTEGER NOT NULL REFERENCES people(id), site INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('prayer','ancestor_rite','fast','charity','study')),
    outcome TEXT NOT NULL CHECK(outcome IN ('observed','missed','relief_given','learning')),
    UNIQUE(movement,participant,year,kind)
);
CREATE INDEX religious_practices_by_site ON religious_practices(site,year DESC);
CREATE TABLE sacred_sites(
    id INTEGER PRIMARY KEY, movement INTEGER NOT NULL REFERENCES religious_movements(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), established_year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('shrine','grave','spring','mount','hall')),
    status TEXT NOT NULL CHECK(status IN ('open','neglected','ruined')),
    UNIQUE(movement,settlement,kind)
);
CREATE TABLE religious_texts(
    id INTEGER PRIMARY KEY, movement INTEGER NOT NULL REFERENCES religious_movements(id),
    author INTEGER NOT NULL REFERENCES people(id), parent INTEGER REFERENCES religious_texts(id),
    created_year INTEGER NOT NULL, title TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('founding','commentary','reform')),
    preservation INTEGER NOT NULL DEFAULT 100 CHECK(preservation BETWEEN 0 AND 100)
);
CREATE INDEX religious_texts_by_movement ON religious_texts(movement,created_year DESC);
CREATE TABLE religious_reforms(
    id INTEGER PRIMARY KEY, movement INTEGER NOT NULL REFERENCES religious_movements(id), author INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, text INTEGER REFERENCES religious_texts(id), topic TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('adopted','contested','rejected'))
);
CREATE TABLE pilgrimages(
    id INTEGER PRIMARY KEY, movement INTEGER NOT NULL REFERENCES religious_movements(id), pilgrim INTEGER NOT NULL REFERENCES people(id),
    destination INTEGER NOT NULL REFERENCES sacred_sites(id), departed_year INTEGER NOT NULL, arrived_year INTEGER,
    outcome TEXT NOT NULL CHECK(outcome IN ('planned','completed','abandoned')),
    UNIQUE(movement,pilgrim,destination,departed_year)
);
CREATE INDEX pilgrimages_by_movement ON pilgrimages(movement,outcome,departed_year DESC);
CREATE TABLE venerated_people(
    person INTEGER PRIMARY KEY REFERENCES people(id), death_event INTEGER NOT NULL REFERENCES events(id),
    movement INTEGER REFERENCES religious_movements(id), recognized_year INTEGER NOT NULL,
    sponsor INTEGER NOT NULL REFERENCES people(id), meaning TEXT NOT NULL,
    remembrance INTEGER NOT NULL CHECK(remembrance BETWEEN 1 AND 100), status TEXT NOT NULL CHECK(status IN ('remembered','fading'))
);
CREATE INDEX venerated_by_movement ON venerated_people(movement,status,recognized_year DESC);
"""

DOCTRINES = ('ancestral', 'ascetic', 'harmony', 'mandate', 'mercy')
TITLES = ('Lantern Path', 'Jade Hearth', 'Still Water Order', 'Dawn Bell Sect', 'Iron Vow Faith', 'Cloud Ancestor Way')
DISPUTES = ('ritual calendar', 'scripture translation', 'offerings rule', 'succession lineage')
PRACTICES = ('prayer', 'ancestor_rite', 'fast', 'charity', 'study')
SACRED_KINDS = ('shrine', 'grave', 'spring', 'mount', 'hall')


@dataclass(frozen=True)
class FaithState:
    """Compact summary separating social adherence from optional supernatural faith."""
    adherents: int
    faith_power: int


def _seed_movements(db, year, seed):
    existing = db.execute('SELECT count(*) FROM religious_movements').fetchone()[0]
    if existing >= 4:
        return
    founder = db.execute(
        '''SELECT id,home FROM people WHERE death IS NULL AND (?-birth)>=25
           ORDER BY realm DESC,id LIMIT 1''',
        (year,),
    ).fetchone()
    if not founder:
        return
    rng = rng_for(seed, 'religion-found', founder[0], year)
    if existing > 0 and rng.randrange(100) >= 18:
        return
    name = f'{TITLES[rng.randrange(len(TITLES))]} ({year})'
    doctrine = DOCTRINES[rng.randrange(len(DOCTRINES))]
    movement = db.execute(
        '''INSERT OR IGNORE INTO religious_movements
           (name,founder,origin_site,founded_year,doctrine,adherents,faith_power,status)
           VALUES(?,?,?,?,?,12,0,'active')''',
        (name, founder[0], founder[1], year, doctrine),
    ).lastrowid
    if movement:
        db.execute('''INSERT OR IGNORE INTO religious_affiliations
            (person,movement,joined_year,left_year,commitment,route) VALUES(?,?,?,NULL,80,'founder')''',
                   (founder[0], movement, year))
        text = db.execute('''INSERT INTO religious_texts(movement,author,parent,created_year,title,kind,preservation)
            VALUES(?,?,NULL,?,?, 'founding',100)''',
                          (movement, founder[0], year, f'Founding words of {name}')).lastrowid
        db.execute('''INSERT INTO sacred_sites(movement,settlement,established_year,kind,status)
            VALUES(?,?,?,'shrine','open')''', (movement, founder[1], year))
        db.execute('''INSERT INTO religious_reforms(movement,author,year,text,topic,outcome)
            VALUES(?,?,?,?,?,'adopted')''', (movement, founder[0], year, text, 'founding teaching'))


def _maintain_affiliations(db, year, seed):
    """Make adherence an attributable personal choice, not a hidden count."""
    movements = db.execute('''SELECT id,origin_site,adherents,status FROM religious_movements
        WHERE status IN ('active','fragmented') ORDER BY id''').fetchall()
    for mid, site, reported, _ in movements:
        active = db.execute('''SELECT count(*) FROM religious_affiliations a JOIN people p ON p.id=a.person
            WHERE a.movement=? AND a.left_year IS NULL AND p.death IS NULL''', (mid,)).fetchone()[0]
        candidates = db.execute('''SELECT p.id FROM people p WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=14
            AND NOT EXISTS(SELECT 1 FROM religious_affiliations a WHERE a.person=p.id AND a.left_year IS NULL)
            ORDER BY p.id LIMIT 48''', (site, year)).fetchall()
        target = min(max(1, reported), max(1, len(candidates) + active))
        for (person,) in candidates:
            if active >= target:
                break
            rng = rng_for(seed, 'religion-affiliation', mid, person, year)
            if rng.randrange(100) < 18:
                route = ('family', 'festival', 'conversion')[rng.randrange(3)]
                db.execute('''INSERT INTO religious_affiliations(person,movement,joined_year,left_year,commitment,route)
                    VALUES(?,?,?,NULL,?,?)''', (person, mid, year, 35 + rng.randrange(46), route))
                active += 1
        # The movement's public total is derived from retained individual membership.
        db.execute('UPDATE religious_movements SET adherents=? WHERE id=?', (active, mid))


def _practice_and_pilgrimage(db, year, seed):
    memberships = db.execute('''SELECT a.person,a.movement,p.home,a.commitment FROM religious_affiliations a
        JOIN people p ON p.id=a.person JOIN religious_movements m ON m.id=a.movement
        WHERE a.left_year IS NULL AND p.death IS NULL AND m.status IN ('active','fragmented')
        ORDER BY a.movement,a.person LIMIT 240''').fetchall()
    for person, movement, home, commitment in memberships:
        rng = rng_for(seed, 'religion-practice', movement, person, year)
        if rng.randrange(100) >= min(82, 18 + commitment):
            continue
        kind = PRACTICES[rng.randrange(len(PRACTICES))]
        outcome = 'relief_given' if kind == 'charity' else 'learning' if kind == 'study' else 'observed'
        db.execute('''INSERT OR IGNORE INTO religious_practices(movement,participant,site,year,kind,outcome)
            VALUES(?,?,?,?,?,?)''', (movement, person, home, year, kind, outcome))
        site = db.execute('''SELECT id,settlement FROM sacred_sites WHERE movement=? AND status='open'
            ORDER BY id LIMIT 1''', (movement,)).fetchone()
        if site and home != site[1] and commitment >= 65 and rng.randrange(100) < 8:
            db.execute('''INSERT OR IGNORE INTO pilgrimages(movement,pilgrim,destination,departed_year,arrived_year,outcome)
                VALUES(?,?,?,?,?,'completed')''', (movement, person, site[0], year, year))


def _develop_institutions(db, year, seed):
    for mid, founder, origin, adherents in db.execute('''SELECT id,founder,origin_site,adherents FROM religious_movements
        WHERE status IN ('active','fragmented') ORDER BY id''').fetchall():
        rng = rng_for(seed, 'religion-development', mid, year)
        if adherents >= 8 and rng.randrange(100) < 12:
            kind = SACRED_KINDS[rng.randrange(len(SACRED_KINDS))]
            db.execute('''INSERT OR IGNORE INTO sacred_sites(movement,settlement,established_year,kind,status)
                VALUES(?,?,?,?, 'open')''', (mid, origin, year, kind))
        if adherents >= 18 and rng.randrange(100) < 9:
            author = db.execute('''SELECT person FROM religious_affiliations WHERE movement=? AND left_year IS NULL
                ORDER BY commitment DESC,person LIMIT 1''', (mid,)).fetchone()
            if author:
                parent = db.execute('SELECT id FROM religious_texts WHERE movement=? ORDER BY created_year DESC,id DESC LIMIT 1', (mid,)).fetchone()
                text = db.execute('''INSERT INTO religious_texts(movement,author,parent,created_year,title,kind,preservation)
                    VALUES(?,?,?,?,?,'reform',100)''', (mid, author[0], parent[0] if parent else None, year,
                                                        f'Reading of doctrine #{mid}, {year}')).lastrowid
                outcome = ('adopted', 'contested', 'rejected')[rng.randrange(3)]
                db.execute('''INSERT INTO religious_reforms(movement,author,year,text,topic,outcome)
                    VALUES(?,?,?,?,?,?)''', (mid, author[0], year, text,
                                              DISPUTES[rng.randrange(len(DISPUTES))], outcome))


def _venerate_recorded_lives(db, year, seed):
    """Recognition is tied to an actual death record and a living sponsor's meaning."""
    deaths = db.execute('''SELECT e.id,p.id,p.home FROM events e JOIN people p ON p.id=e.person
        WHERE e.year=? AND e.kind='death' AND p.death=? AND p.home IS NOT NULL
        ORDER BY e.id LIMIT 32''', (year - 1, year - 1)).fetchall()
    for event, person, home in deaths:
        # A recorded social footprint, rather than post-hoc prose, is the eligibility basis.
        footprint = db.execute('''SELECT count(*) FROM decisions WHERE (actor=? OR target=?) AND year>=?''',
                               (person, person, max(0, year - 18))).fetchone()[0]
        if footprint < 3:
            continue
        sponsor = db.execute('''SELECT a.person,a.movement FROM religious_affiliations a JOIN people p ON p.id=a.person
            WHERE p.home=? AND p.death IS NULL AND a.left_year IS NULL
            ORDER BY a.commitment DESC,a.person LIMIT 1''', (home,)).fetchone()
        if not sponsor:
            continue
        rng = rng_for(seed, 'religious-veneration', person, sponsor[1], year)
        if rng.randrange(100) >= min(35, 5 + footprint * 3):
            continue
        meaning = ('service remembered', 'kinship example', 'act of mercy', 'steadfast witness')[rng.randrange(4)]
        db.execute('''INSERT OR IGNORE INTO venerated_people
            (person,death_event,movement,recognized_year,sponsor,meaning,remembrance,status)
            VALUES(?,?,?,?,?,?,?,'remembered')''',
                   (person, event, sponsor[1], year, sponsor[0], meaning, min(100, 35 + footprint * 4)))
    db.execute('''UPDATE venerated_people SET remembrance=max(1,remembrance-2),
        status=CASE WHEN remembrance<=3 THEN 'fading' ELSE status END
        WHERE status='remembered' AND recognized_year<?''', (year - 1,))


def _step_movements(db, year, seed):
    faith_enabled = bool(rules.get(db, 'faith-law-enabled'))
    rows = db.execute(
        '''SELECT id,adherents,faith_power,status FROM religious_movements
           WHERE status IN ('active','fragmented') ORDER BY id LIMIT 16'''
    ).fetchall()
    for mid, adherents, faith_p, status in rows:
        rng = rng_for(seed, 'religion-step', mid, year)
        delta = rng.randrange(7) - 2
        new_adh = max(0, adherents + delta)
        # Belief carries zero supernatural power unless faith law is explicitly enabled.
        new_fp = (faith_p + max(0, new_adh // 20)) if faith_enabled else 0
        if new_adh == 0:
            new_status = 'dormant'
        elif new_adh >= 45 and rng.randrange(100) < 6:
            departed = new_adh // 4
            new_adh -= departed
            new_status = 'fragmented'
            topic = DISPUTES[rng.randrange(len(DISPUTES))]
            db.execute(
                '''INSERT INTO religious_schisms(parent_movement,year,dispute_topic,departed_adherents)
                   VALUES(?,?,?,?)''',
                (mid, year, topic, departed),
            )
        else:
            new_status = status
        db.execute(
            '''UPDATE religious_movements
               SET adherents=?,faith_power=?,status=? WHERE id=?''',
            (new_adh, new_fp, new_status, mid),
        )


def step(world, year):
    if not rules.get(world.db, 'religion-doctrines-enabled'):
        return
    _seed_movements(world.db, year, world.seed)
    _step_movements(world.db, year, world.seed)
    _maintain_affiliations(world.db, year, world.seed)
    _practice_and_pilgrimage(world.db, year, world.seed)
    _develop_institutions(world.db, year, world.seed)
    _venerate_recorded_lives(world.db, year, world.seed)


def inspect(db, page=1):
    """Display movements with their attributable membership and institutions."""
    for mid, name, site_id, fy, doc, adh, fp, status in page_rows(
        db,
        '''SELECT id,name,origin_site,founded_year,doctrine,adherents,faith_power,status
           FROM religious_movements ORDER BY adherents DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Movement #{mid} | {name} (site #{site_id}, yr {fy}) | '
            f'{doc} | adherents {adh} | faith {fp} | {status}'
        )
        members = db.execute('''SELECT count(*) FROM religious_affiliations
            WHERE movement=? AND left_year IS NULL''', (mid,)).fetchone()[0]
        sites = db.execute('''SELECT count(*) FROM sacred_sites WHERE movement=? AND status='open' ''', (mid,)).fetchone()[0]
        texts = db.execute('SELECT count(*) FROM religious_texts WHERE movement=?', (mid,)).fetchone()[0]
        pilgrims = db.execute('''SELECT count(*) FROM pilgrimages WHERE movement=? AND outcome='completed' ''', (mid,)).fetchone()[0]
        venerated = db.execute('''SELECT count(*) FROM venerated_people WHERE movement=? AND status='remembered' ''', (mid,)).fetchone()[0]
        print(f'  members {members} | open sacred sites {sites} | texts {texts} | pilgrimages {pilgrims} | venerated {venerated}')
