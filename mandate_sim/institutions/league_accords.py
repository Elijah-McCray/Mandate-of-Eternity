"""League-to-league diplomacy, commercial preferences, and border arbitration."""

from collections import defaultdict

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE league_frontiers(
    first INTEGER NOT NULL REFERENCES federations(id), second INTEGER NOT NULL REFERENCES federations(id),
    contact INTEGER NOT NULL, changed INTEGER NOT NULL,
    goodwill INTEGER NOT NULL CHECK(goodwill BETWEEN 0 AND 100),
    friction INTEGER NOT NULL CHECK(friction BETWEEN 0 AND 100),
    PRIMARY KEY(first,second), CHECK(first<second)
);
CREATE TABLE league_summits(
    id INTEGER PRIMARY KEY, first INTEGER NOT NULL, second INTEGER NOT NULL, year INTEGER NOT NULL,
    host INTEGER NOT NULL REFERENCES settlements(id), delegate INTEGER REFERENCES people(id),
    question TEXT NOT NULL, support_a INTEGER NOT NULL, support_b INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('agreement','mediation','adjourned')),
    UNIQUE(first,second,year), FOREIGN KEY(first,second) REFERENCES league_frontiers(first,second)
);
CREATE TABLE league_accords(
    id INTEGER PRIMARY KEY, first INTEGER NOT NULL, second INTEGER NOT NULL,
    summit INTEGER NOT NULL UNIQUE REFERENCES league_summits(id),
    signed INTEGER NOT NULL, expires INTEGER NOT NULL, ended INTEGER,
    condition TEXT NOT NULL, FOREIGN KEY(first,second) REFERENCES league_frontiers(first,second)
);
CREATE UNIQUE INDEX current_league_accord ON league_accords(first,second) WHERE ended IS NULL;
CREATE INDEX league_accords_second ON league_accords(second,first) WHERE ended IS NULL;
"""


def borders(db):
    """Borders.

    Parameters: db.
    """
    links = defaultdict(list)
    for first, second, a, b, trust, pact, road in db.execute('''SELECT r.first,r.second,l.federation,m.federation,
        r.trust,r.pact_since,coalesce(d.condition,0)
        FROM regional_relations r JOIN federation_members l ON l.settlement=r.first AND l.left IS NULL
        JOIN federation_members m ON m.settlement=r.second AND m.left IS NULL
        LEFT JOIN roads d ON d.first=r.first AND d.second=r.second
        WHERE l.federation<>m.federation ORDER BY r.first,r.second'''):
        key = tuple(sorted((a, b)))
        links[key].append((first, second, trust, pact is not None, road))
    return links


def summit_support(db, year, league, purpose, seed):
    """Summit support.

    Parameters: db, year, league, purpose, seed.
    """
    ballots = db.execute('''SELECT s.id,s.shortage,s.population,c.policy,coalesce(k.cohesion,50)
        FROM federation_members m JOIN settlements s ON s.id=m.settlement JOIN councils c ON c.settlement=s.id
        LEFT JOIN settlement_cohesion k ON k.settlement=s.id
        WHERE m.federation=? AND m.left IS NULL ORDER BY s.id''', (league,)).fetchall()
    yes = 0
    for town, shortage, pop, policy, cohesion in ballots:
        threshold = cohesion
        if purpose == 'open markets':
            threshold += 14 if policy in ('roads', 'workshops') else 0
            threshold -= min(16, shortage * 80 // max(1, pop))
        elif purpose == 'relief access':
            threshold += 15 if shortage or policy == 'clinics' else 4
        else:
            threshold += 12 if policy == 'roads' else 3
        yes += rng_for(seed, 'summit-vote', town, league, year).randrange(100) < threshold
    return yes * 100 // max(1, len(ballots))


def convene(db, year, seed, first, second, goodwill, friction, frontier):
    """Convene.

    Parameters: db, year, seed, first, second, goodwill, friction, frontier.
    """
    if (first + second + year) % 5 or goodwill < 35:
        return goodwill, friction
    seat = db.execute('SELECT seat,mandate FROM federations WHERE id=?', (first,)).fetchone()
    other = db.execute('SELECT seat,mandate FROM federations WHERE id=?', (second,)).fetchone()
    home = seat[0] if (first + year) % 2 else other[0]
    official = db.execute('SELECT leader FROM councils WHERE settlement=?', (home,)).fetchone()
    if not official or official[0] is None:
        return goodwill, friction
    purpose = 'safe roads' if friction >= 55 else 'relief access' if 'relief' in (
        seat[1], other[1]) else 'open markets'
    left = summit_support(db, year, first, purpose, seed)
    right = summit_support(db, year, second, purpose, seed)
    prevailing = min(left, right)
    active = db.execute('SELECT 1 FROM league_accords WHERE first=? AND second=? AND ended IS NULL',
                        (first, second)).fetchone()
    outcome = 'adjourned'
    if prevailing >= 55 and goodwill >= 63 and friction < 51 and not active:
        outcome = 'agreement'
    elif prevailing >= 50:
        outcome = 'mediation'
    identity = db.execute('''INSERT INTO league_summits(first,second,year,host,delegate,question,support_a,support_b,outcome)
        VALUES(?,?,?,?,?,?,?,?,?)''', (first, second, year, home, official[0], purpose, left, right, outcome)).lastrowid
    if outcome == 'agreement':
        db.execute('''INSERT INTO league_accords(first,second,summit,signed,expires,condition)
            VALUES(?,?,?,?,?,?)''', (first, second, identity, year, year + 9, purpose))
        goodwill += 8
        friction -= 9
    elif outcome == 'mediation':
        goodwill += 4
        friction -= 13
        for a, b, _, _, _ in frontier:
            db.execute(
                'UPDATE regional_relations SET trust=min(100,trust+3) WHERE first=? AND second=?', (a, b))
    else:
        goodwill -= 2
    detail = f'Summit #{identity} between league #{first} and league #{second}: {purpose}, {outcome}'
    ev = record(db, year, 'league_summit_' + outcome, official[0], detail)
    if outcome in ('agreement', 'mediation') and db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'"
    ).fetchone():
        from mandate_sim.society import news
        news.add_notice(db, year, seat[0], 'government', detail,
                        event=ev, witness=official[0], lifetime=7)
        if other[0] != seat[0]:
            news.add_notice(db, year, other[0], 'government', detail,
                            event=None, witness=official[0], lifetime=7)
    return goodwill, friction


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    frontiers = borders(db)
    for (first, second), edges in frontiers.items():
        trust = sum(edge[2] for edge in edges) // len(edges)
        db.execute('INSERT OR IGNORE INTO league_frontiers VALUES(?,?,?,?,?,?)',
                   (first, second, year, year, trust, 30))
        goodwill, friction = db.execute('SELECT goodwill,friction FROM league_frontiers WHERE first=? AND second=?',
                                        (first, second)).fetchone()
        bridges = sum(edge[3] and edge[4] >= 35 for edge in edges)
        pressure = sum(edge[2] < 35 for edge in edges)
        goodwill += (trust - goodwill) // 7 + min(4, bridges) - pressure
        friction += pressure * 3 - min(7, bridges)
        goodwill, friction = convene(db, year, seed, first, second, goodwill, friction, edges)
        db.execute('UPDATE league_frontiers SET goodwill=?,friction=?,changed=? WHERE first=? AND second=?',
                   (max(0, min(100, goodwill)), max(0, min(100, friction)), year, first, second))
    ended = db.execute('''UPDATE league_accords SET ended=? WHERE ended IS NULL AND (
        expires<=? OR EXISTS (SELECT 1 FROM federations f WHERE f.id IN (league_accords.first,league_accords.second)
            AND f.dissolved IS NOT NULL)
        OR EXISTS (SELECT 1 FROM league_frontiers r WHERE r.first=league_accords.first AND r.second=league_accords.second
            AND (r.changed<? OR r.friction>=77 OR r.goodwill<30))) RETURNING id''', (year, year, year - 2)).fetchall()
    for (identity,) in sorted(ended):
        record(db, year, 'league_accord_ended', None, f'League accord #{identity} ended')


def inspect(db, league=None):
    """Inspect.

    Parameters: db, league.
    """
    for left, right, goodwill, friction, terms in db.execute('''SELECT
        f.first,
        f.second,
        f.goodwill,
        f.friction,
        a.condition
    FROM league_frontiers f LEFT JOIN league_accords a ON a.first=f.first AND a.second=f.second AND a.ended IS NULL
        WHERE (? IS NULL OR f.first=? OR f.second=?) ORDER BY f.goodwill DESC,f.first,f.second LIMIT 30''',
                                                             (league, league, league)):
        print(f'League #{left} / #{right} | goodwill {goodwill} | friction {friction}' +
              (f' | {terms}' if terms else ''))
    for identity, left, right, year, question, outcome in db.execute('''SELECT
        id,
        first,
        second,
        year,
        question,
        outcome
    FROM league_summits
        WHERE (? IS NULL OR first=? OR second=?) ORDER BY year DESC,id DESC LIMIT 18''', (league, league, league)):
        print(f'Summit #{identity} | #{left} / #{right} | year {year} | {question} | {outcome}')
