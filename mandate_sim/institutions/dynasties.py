"""Clan pedigrees, ancestral halls, and recorded succession councils."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE clan_pedigrees(
    clan INTEGER NOT NULL REFERENCES organizations(id), person INTEGER NOT NULL REFERENCES people(id),
    linked_parent INTEGER REFERENCES people(id), generation INTEGER NOT NULL CHECK(generation>=0),
    recorded INTEGER NOT NULL, PRIMARY KEY(clan,person)
);
CREATE INDEX pedigrees_by_parent ON clan_pedigrees(clan,linked_parent,person);
CREATE TABLE ancestral_halls(
    clan INTEGER PRIMARY KEY REFERENCES organizations(id), settlement INTEGER NOT NULL REFERENCES settlements(id),
    opened INTEGER NOT NULL, keeper INTEGER REFERENCES people(id),
    capacity INTEGER NOT NULL CHECK(capacity>=0), closed INTEGER
);
CREATE TABLE hall_records(
    clan INTEGER NOT NULL REFERENCES ancestral_halls(clan), ancestor INTEGER NOT NULL REFERENCES people(id),
    entered INTEGER NOT NULL, citation TEXT NOT NULL, PRIMARY KEY(clan,ancestor)
);
CREATE TABLE clan_council_terms(
    clan INTEGER NOT NULL REFERENCES organizations(id), year INTEGER NOT NULL, selected INTEGER NOT NULL REFERENCES people(id),
    prior INTEGER REFERENCES people(id), ballots INTEGER NOT NULL, PRIMARY KEY(clan,year)
);
CREATE TABLE clan_council_votes(
    clan INTEGER NOT NULL, year INTEGER NOT NULL, adviser INTEGER NOT NULL REFERENCES people(id),
    candidate INTEGER NOT NULL REFERENCES people(id), merit INTEGER NOT NULL,
    PRIMARY KEY(clan,year,adviser), FOREIGN KEY(clan,year) REFERENCES clan_council_terms(clan,year)
);
"""


def link(db, year):
    """Link.

    Parameters: db, year.
    """
    db.execute('''INSERT OR IGNORE INTO clan_pedigrees
        SELECT id,founder,NULL,0,? FROM organizations WHERE kind='clan' AND founder IS NOT NULL''', (year,))
    db.execute('''WITH descendants AS (
      SELECT d.clan,d.person,d.generation,p.id FROM clan_pedigrees d CROSS JOIN people p ON p.mother=d.person
      UNION
      SELECT d.clan,d.person,d.generation,p.id FROM clan_pedigrees d CROSS JOIN people p ON p.father=d.person
    ), connections AS (
      SELECT m.organization AS clan,d.id,d.person AS parent,d.generation+1 AS depth,
        row_number() OVER(PARTITION BY m.organization,d.id ORDER BY d.generation,d.person) AS preferred
      FROM descendants d JOIN memberships m ON m.person=d.id AND m.organization=d.clan AND m.kind='clan'
      WHERE NOT EXISTS (SELECT 1 FROM clan_pedigrees linked WHERE linked.clan=d.clan AND linked.person=d.id)
    ) INSERT INTO clan_pedigrees SELECT clan,id,parent,depth,? FROM connections WHERE preferred=1
        ORDER BY clan,id''', (year,))


def install_halls(db, year):
    """Install halls.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT
        o.id,
        o.home,
        o.leader,
        t.balance
    FROM organizations o
        JOIN clan_treasuries t ON t.clan=o.id WHERE o.kind='clan' AND o.dissolved IS NULL AND o.leader IS NOT NULL
          AND t.balance>=18 AND (o.id+?)%3=0 AND NOT EXISTS(SELECT 1 FROM ancestral_halls a WHERE a.clan=o.id)
        ORDER BY o.id''', (year,)).fetchall()
    for clan, home, leader, balance in candidates:
        db.execute('UPDATE clan_treasuries SET balance=balance-12 WHERE clan=?', (clan,))
        db.execute('INSERT INTO ancestral_halls VALUES(?,?,?,?,?,NULL)',
                   (clan, home, year, leader, 6 + balance // 8))
        record(db, year, 'ancestral_hall_opened', leader,
               f'Clan #{clan} opened an ancestral hall in settlement #{home}')


def maintain_halls(db, year):
    """Maintain halls.

    Parameters: db, year.
    """
    db.execute('''UPDATE ancestral_halls SET closed=? WHERE closed IS NULL AND EXISTS (
        SELECT 1 FROM organizations o WHERE o.id=ancestral_halls.clan AND o.dissolved IS NOT NULL)''', (year,))
    db.execute('''UPDATE ancestral_halls SET keeper=o.leader FROM organizations o
        WHERE o.id=ancestral_halls.clan AND ancestral_halls.closed IS NULL AND o.leader IS NOT NULL
        AND (ancestral_halls.keeper IS NULL OR ancestral_halls.keeper<>o.leader)''')
    for clan, keeper, limit in db.execute('''SELECT h.clan,h.keeper,h.capacity-count(r.ancestor)
        FROM ancestral_halls h LEFT JOIN hall_records r ON r.clan=h.clan WHERE h.closed IS NULL
        GROUP BY h.clan HAVING h.capacity-count(r.ancestor)>0 ORDER BY h.clan''').fetchall():
        entries = db.execute('''WITH candidates(person,citation,realm,death) AS (
            SELECT p.id,coalesce(m.distinction,'clan founder'),p.realm,p.death
            FROM organizations o JOIN people p ON p.id=o.founder
            LEFT JOIN memorials m ON m.person=p.id WHERE o.id=? AND p.death IS NOT NULL
            UNION
            SELECT m.person,m.distinction,m.realm,m.year FROM memorials m
            JOIN memberships a ON a.person=m.person AND a.kind='clan' WHERE a.organization=?
        ) SELECT c.person,c.citation FROM candidates c WHERE NOT EXISTS (
            SELECT 1 FROM hall_records r WHERE r.clan=? AND r.ancestor=c.person)
            ORDER BY c.realm DESC,c.death,c.person LIMIT ?''', (clan, clan, clan, min(3, limit))).fetchall()
        db.executemany('INSERT INTO hall_records VALUES(?,?,?,?)',
                       ((clan, ancestor, year, citation) for ancestor, citation in entries))
        if entries:
            record(db, year, 'clan_ancestors_recorded', keeper,
                   f'Clan #{clan} recorded {len(entries)} ancestors')


def vote_for(db, adviser, options, leader):
    """Vote for.

    Parameters: db, adviser, options, leader.
    """
    attitudes = dict((target, (trust, resentment)) for target, trust, resentment in db.execute(
        'SELECT target,trust,resentment FROM relationships WHERE actor=?', (adviser,)))
    ranked = []
    for pid, loyalty, skill, realm, generation, joined in options:
        trust, resentment = attitudes.get(pid, (42, 0))
        pedigree = max(0, 20 - (generation - 1) * 4) if generation is not None else 0
        score = loyalty // 4 + skill // 5 + realm * 5 + pedigree + (trust - resentment) // 4
        score += 5 * int(leader == pid) + 3 * int(adviser == pid)
        ranked.append((score, -pid, pid))
    selected = max(ranked)
    return selected[2], selected[0]


def evaluate(db, year):
    """Evaluate.

    Parameters: db, year.
    """
    for clan, home, leader in db.execute('''SELECT
        o.id,
        o.home,
        o.leader
    FROM organizations o
        JOIN ancestral_halls h ON h.clan=o.id AND h.closed IS NULL
        WHERE o.kind='clan' AND o.dissolved IS NULL AND (o.id+?)%9=0 ORDER BY o.id''', (year,)).fetchall():
        options = db.execute('''SELECT
            p.id,
            p.loyalty,
            p.comprehension,
            p.realm,
            d.generation,
            m.joined
        FROM memberships m JOIN people p ON p.id=m.person
            LEFT JOIN clan_pedigrees d ON d.clan=m.organization AND d.person=m.person
            WHERE m.organization=? AND p.home=? AND p.death IS NULL AND p.birth<=?-24
            ORDER BY p.loyalty+p.comprehension+p.realm*10 DESC,m.joined,p.id LIMIT 8''', (clan, home, year)).fetchall()
        if len(options) < 3:
            continue
        ballots = []
        counts = {}
        for pid, *_ in options:
            winner, merit = vote_for(db, pid, options, leader)
            ballots.append((clan, year, pid, winner, merit))
            counts[winner] = counts.get(winner, 0) + 1
        selected = max(counts, key=lambda person: (counts[person], person == leader, -person))
        db.execute('INSERT INTO clan_council_terms VALUES(?,?,?,?,?)',
                   (clan, year, selected, leader, len(ballots)))
        db.executemany('INSERT INTO clan_council_votes VALUES(?,?,?,?,?)', ballots)
        if selected != leader:
            db.execute('UPDATE organizations SET leader=? WHERE id=?', (selected, clan))
            db.execute('UPDATE ancestral_halls SET keeper=? WHERE clan=?', (selected, clan))
            detail = f'A council in clan #{clan} selected a new leader'
            ev = record(db, year, 'clan_leader_elected', selected, detail)
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'").fetchone():
                from mandate_sim.society import news
                news.add_notice(db, year, home, 'clan affairs', detail,
                                event=ev, witness=selected, lifetime=5)


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    link(db, year)
    install_halls(db, year)
    maintain_halls(db, year)
    evaluate(db, year)


def inspect(db, clan):
    """Inspect.

    Parameters: db, clan.
    """
    row = db.execute(
        'SELECT settlement,keeper,opened,closed FROM ancestral_halls WHERE clan=?', (clan,)).fetchone()
    if row:
        home, person, opened, closed = row
        print(f'Ancestral hall | settlement #{home} | keeper #{person} | opened {opened}' +
              (f' | closed {closed}' if closed is not None else ''))
    for generation, count in db.execute('''SELECT generation,count(*) FROM clan_pedigrees
        WHERE clan=? GROUP BY generation ORDER BY generation''', (clan,)):
        print(f'Generation {generation} | {count} recorded')
    for pid, citation, year in db.execute('SELECT ancestor,citation,entered FROM hall_records WHERE clan=? ORDER BY entered DESC,ancestor LIMIT 20', (clan,)):
        print(f'  Ancestor #{pid} | entered {year} | {citation}')
