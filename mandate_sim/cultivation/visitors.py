"""Rare journeys from the upper realm, audiences, and named legacies."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.cultivation import compatible, invent, learn
from mandate_sim.world.rules import get
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE upper_visitors(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, origin TEXT NOT NULL, interest TEXT NOT NULL,
    home INTEGER NOT NULL REFERENCES settlements(id), host INTEGER REFERENCES people(id),
    arrived INTEGER NOT NULL, due INTEGER NOT NULL, departed INTEGER,
    reputation INTEGER NOT NULL CHECK(reputation BETWEEN 0 AND 100)
);
CREATE UNIQUE INDEX present_visitor_at_town ON upper_visitors(home) WHERE departed IS NULL;
CREATE INDEX visitor_next_audience ON upper_visitors(due) WHERE departed IS NULL;
CREATE TABLE visitor_audiences(
    id INTEGER PRIMARY KEY, visitor INTEGER NOT NULL REFERENCES upper_visitors(id),
    person INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    kind TEXT NOT NULL, received INTEGER NOT NULL CHECK(received>=0),
    technique INTEGER REFERENCES techniques(id), UNIQUE(visitor,person)
);
CREATE INDEX audiences_by_person ON visitor_audiences(person,year);
CREATE TABLE visitor_gifts(
    visitor INTEGER NOT NULL REFERENCES upper_visitors(id), person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, effect TEXT NOT NULL, strength INTEGER NOT NULL,
    expires INTEGER NOT NULL, PRIMARY KEY(visitor,person)
);
CREATE INDEX visitor_gifts_active ON visitor_gifts(expires,person);
"""


@dataclass(frozen=True)
class Origin:
    """Origin data and behavior."""
    name: str
    interest: str
    titles: tuple


ORIGINS = (
    Origin('Abode of the Pale River', 'knowledge',
           ('Keeper of Echoes', 'Veiled Scribe', 'Scholar of Mists')),
    Origin('Terraces Beyond Night', 'cultivation',
           ('Wayfarer of Stars', 'Bearer of Dusk', 'Silent Observer')),
    Origin('Glass Orchard', 'hospitality', ('Jade Visitor', 'Keeper of Seeds', 'Guest of the Dawn')),
)


def arrive(world, year):
    """Arrive.

    Parameters: world, year.
    """
    db = world.db
    rate = get(db, 'visitor-rate')
    if year < 18 or not rate:
        return
    seed = int(world.meta('seed'))
    places = db.execute('''SELECT s.id,s.qi,c.leader,coalesce(e.infrastructure,0),s.name FROM settlements s
        JOIN councils c ON c.settlement=s.id LEFT JOIN settlement_economy e ON e.settlement=s.id
        WHERE s.qi>=65 AND s.shortage=0 AND s.population>=120 AND c.leader IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM upper_visitors v WHERE v.home=s.id AND v.departed IS NULL)
        ORDER BY s.id''').fetchall()
    for sid, qi, host, works, settlement in places:
        rng = rng_for(seed, 'upper-visitor', sid, year)
        odds = (15 + (qi - 65) * 2 + works // 4) * rate // 100
        if rng.randrange(10000) >= odds:
            continue
        source = rng.choice(ORIGINS)
        title = rng.choice(source.titles)
        reputation = 48 + rng.randrange(42)
        vid = db.execute('''INSERT INTO upper_visitors(name,origin,interest,home,host,arrived,due,reputation)
            VALUES(?,?,?,?,?,?,?,?)''', (title, source.name, source.interest, sid, host, year, year + 1, reputation)).lastrowid
        record(db, year, 'upper_visitor_arrived', host,
               f'{title} #{vid} from {source.name} arrived at {settlement}')


def candidates(db, sid, year, vid, kind):
    # The ordering predicate comes from a fixed list of simulation interests.
    """Candidates.

    Parameters: db, sid, year, vid, kind.
    """
    preferences = {
        'knowledge': 'p.comprehension*2+p.aptitude+p.realm*16',
        'cultivation': 'p.realm*38+p.aptitude+p.comprehension',
        'hospitality': 'p.loyalty+p.comprehension+coalesce(n.reputation,50)',
    }
    return db.execute(f'''SELECT p.id,p.home,p.name,p.root,p.realm,p.ambition,p.loyalty,p.comprehension,
        p.bone,p.physique FROM people p LEFT JOIN npc_state n ON n.person=p.id
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=18
            AND (p.realm>=1 OR p.physique=1 OR (?='hospitality' AND p.loyalty>=65))
            AND NOT EXISTS (SELECT 1 FROM visitor_audiences a WHERE a.visitor=? AND a.person=p.id)
            AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
            AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY {preferences[kind]} DESC,p.id LIMIT 3''', (sid, year, kind, vid)).fetchall()


def share_knowledge(db, year, person, rng, visitor_id):
    """Share knowledge.

    Parameters: db, year, person, rng, visitor_id.
    """
    pid, home, _, root, _, _, _, _, _, physique = person
    if not (root or physique):
        return None
    source = db.execute('''SELECT
        t.id,
        t.affinity
    FROM techniques t JOIN knowledge k ON k.technique=t.id
        JOIN people p ON p.id=k.person WHERE p.home=? AND p.death IS NULL AND k.mastery>=38 AND k.person<>?
        AND NOT EXISTS (SELECT 1 FROM knowledge known WHERE known.person=? AND known.technique=t.id)
        ORDER BY t.power DESC,k.mastery DESC,t.id LIMIT 12''', (home, pid, pid)).fetchall()
    for technique, affinity in source:
        if compatible(root, physique, affinity) and learn(
                db, year, pid, technique, mastery=28,
                source_type='visitor teaching', source_id=visitor_id):
            return technique
    parent = db.execute('SELECT technique FROM knowledge WHERE person=? AND mastery>=35 ORDER BY mastery DESC LIMIT 1',
                        (pid,)).fetchone()
    return invent(db, year, person, parent[0] if parent else None, rng)


def hold_audiences(world, year):
    """Hold audiences.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    ready = db.execute('''SELECT
        v.id,
        v.home,
        v.host,
        v.interest,
        v.reputation,
        v.arrived,
        s.shortage,
        v.name
    FROM upper_visitors v JOIN settlements s ON s.id=v.home
        WHERE v.departed IS NULL AND v.due<=? ORDER BY v.id''', (year,)).fetchall()
    for vid, sid, host, kind, reputation, arrived, shortage, name in ready:
        if shortage or year - arrived >= 4:
            db.execute('UPDATE upper_visitors SET departed=? WHERE id=?', (year, vid))
            record(db, year, 'upper_visitor_departed', host,
                   f'{name} #{vid} departed settlement #{sid}')
            continue
        for person in candidates(db, sid, year, vid, kind):
            pid = person[0]
            rng = rng_for(seed, 'audience', vid, pid, year)
            amount = 3 + reputation // 13 + rng.randrange(4)
            technique = share_knowledge(db, year, person, rng, vid) if kind == 'knowledge' else None
            if kind == 'cultivation':
                db.execute('INSERT INTO visitor_gifts VALUES(?,?,?,\'clarity\',?,?)',
                           (vid, pid, year, max(1, amount // 3), year + 3))
            elif kind == 'hospitality':
                db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person) DO UPDATE
                    SET amount=personal_savings.amount+excluded.amount''', (pid, amount))
            db.execute('''INSERT INTO visitor_audiences(visitor,person,year,kind,received,technique)
                VALUES(?,?,?,?,?,?)''', (vid, pid, year, kind, amount, technique))
            record(db, year, 'upper_visitor_audience', pid,
                   f'Held a {kind} audience with upper visitor #{vid}')
        db.execute('UPDATE upper_visitors SET due=? WHERE id=?', (year + 1, vid))


def apply_gifts(db, year, preset):
    """Apply gifts.

    Parameters: db, year, preset.
    """
    db.execute('''WITH gifts AS MATERIALIZED (
        SELECT person,max(strength) strength FROM visitor_gifts WHERE year<? AND expires>=? GROUP BY person
    ) UPDATE people SET progress=progress+g.strength FROM gifts g
        WHERE people.id=g.person AND death IS NULL AND realm<10 AND (root>0 OR physique>0)
            AND EXISTS(SELECT 1 FROM ordinary_practice pr WHERE pr.person=people.id
                       AND pr.year=? AND pr.outcome='practiced')
            AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=people.id AND i.resolved IS NULL)
            AND (?<>'dawn' OR EXISTS (SELECT 1 FROM knowledge n WHERE n.person=people.id AND n.mastery>=15))''',
               (year, year, year, preset))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    hold_audiences(world, year)
    arrive(world, year)


def inspect(db, requested=None):
    """Inspect.

    Parameters: db, requested.
    """
    for vid, name, origin, kind, home, host, arrived, departed in db.execute('''SELECT
        id,
        name,
        origin,
        interest,
        home,
        host,
        arrived,
        departed
    FROM upper_visitors WHERE (? IS NULL OR id=?)
        ORDER BY arrived DESC,id DESC LIMIT 30''', (requested, requested)):
        print(f'Visitor #{vid} {name} from {origin} | interest {kind} | settlement #{home} | host #{host} '
              f'| arrived {arrived}' + (f' | departed {departed}' if departed is not None else ''))
    if requested is not None:
        for pid, year, kind, received, technique in db.execute('''SELECT
            person,
            year,
            kind,
            received,
            technique
        FROM visitor_audiences WHERE visitor=? ORDER BY year,person''', (requested,)):
            print(f'  Year {year} | person #{pid} | {kind} | value {received}' +
                  (f' | technique #{technique}' if technique else ''))
