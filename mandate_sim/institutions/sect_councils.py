"""Sect offices, leadership ballots, and sponsorship of working disciples."""

from collections import Counter

from mandate_sim.world.civilization import record
from mandate_sim.institutions.sect_finance import post as record_funds
from mandate_sim.society.society import rng_for
from mandate_sim.economy import labor_capacity


SCHEMA = """
CREATE TABLE sect_offices(
    sect INTEGER NOT NULL REFERENCES organizations(id), post TEXT NOT NULL,
    person INTEGER NOT NULL REFERENCES people(id), appointed INTEGER NOT NULL,
    relieved INTEGER, PRIMARY KEY(sect,post,appointed)
);
CREATE UNIQUE INDEX held_sect_office ON sect_offices(sect,post) WHERE relieved IS NULL;
CREATE UNIQUE INDEX one_appointed_post ON sect_offices(sect,person) WHERE relieved IS NULL;
CREATE TABLE sect_leadership_ballots(
    sect INTEGER NOT NULL REFERENCES organizations(id), year INTEGER NOT NULL,
    incumbent INTEGER NOT NULL REFERENCES people(id), victor INTEGER NOT NULL REFERENCES people(id),
    reason TEXT NOT NULL, votes INTEGER NOT NULL, PRIMARY KEY(sect,year)
);
CREATE TABLE sect_elector_votes(
    sect INTEGER NOT NULL, year INTEGER NOT NULL, elector INTEGER NOT NULL REFERENCES people(id),
    candidate INTEGER NOT NULL REFERENCES people(id), reasons TEXT NOT NULL,
    PRIMARY KEY(sect,year,elector), FOREIGN KEY(sect,year) REFERENCES sect_leadership_ballots(sect,year)
);
CREATE TABLE sect_sponsorships(
    sect INTEGER NOT NULL REFERENCES organizations(id), person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, post TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
    approved_by INTEGER NOT NULL REFERENCES people(id), PRIMARY KEY(sect,person,year)
);
"""

POSTS = {
    'archivist': 'archives',
    'preceptor': 'outreach',
    'quartermaster': 'expeditions',
}

RANKS = {'initiate': 0, 'disciple': 10, 'steward': 20, 'elder': 35}


def _administration_slots(db, year, people):
    # One shared rate for appointments, elections and sponsorship. Existing
    # saves retain their already-recorded service rate and claim history.
    row = db.execute("SELECT annual_units FROM economic_service_rates WHERE activity='sect administration'").fetchone()
    return labor_capacity.service_slots(db, year, people, 'sect administration', row[0] if row else 6)


def roster(db, sect, town, year):
    """Roster.

    Parameters: db, sect, town, year.
    """
    return db.execute('''SELECT p.id,p.realm,p.loyalty,p.comprehension,
        r.rank,r.merit,coalesce(max(k.mastery),0) FROM sect_responsibilities r
        JOIN people p ON p.id=r.person LEFT JOIN knowledge k ON k.person=p.id
        WHERE r.organization=? AND p.home=? AND p.death IS NULL AND p.birth<=?-18
        GROUP BY p.id ORDER BY r.merit DESC,p.realm DESC,p.id''', (sect, town, year)).fetchall()


def office_merit(post, person):
    """Office merit.

    Parameters: post, person.
    """
    _, realm, loyalty, learning, rank, merit, mastery = person
    common = merit + RANKS[rank]
    if post == 'archivist':
        return common + learning + mastery
    if post == 'preceptor':
        return common + realm * 12 + mastery + loyalty // 2
    return common + 2 * loyalty + realm * 4


def assign_posts(db, sect, year, leader, people):
    """Assign posts.

    Parameters: db, sect, year, leader, people.
    """
    eligible = set(_administration_slots(db, year, [entry[0] for entry in people if entry[0] != leader]))
    available = {entry[0]: entry for entry in people if entry[0] in eligible}

    existing = dict(db.execute(
        'SELECT post,person FROM sect_offices WHERE sect=? AND relieved IS NULL', (sect,)))
    for post, person in existing.items():
        if person not in available or (sect + year) % 5 == 0:
            db.execute('UPDATE sect_offices SET relieved=? WHERE sect=? AND post=? AND relieved IS NULL',
                       (year, sect, post))
        else:
            available.pop(person)
    held = {post for (post,) in db.execute(
        'SELECT post FROM sect_offices WHERE sect=? AND relieved IS NULL', (sect,))}
    for post in POSTS:
        if post in held or not available:
            continue
        winner = max(available.values(), key=lambda entry: (office_merit(post, entry), -entry[0]))
        if winner[5] < 8 and winner[1] < 2:
            continue
        pid = winner[0]
        db.execute('INSERT INTO sect_offices VALUES(?,?,?,?,NULL)', (sect, post, pid, year))
        labor_capacity.record_service(db, year, pid, 'sect administration',
                                      'sect office', sect * 10 + list(POSTS).index(post))
        available.pop(pid)
        if existing.get(post) != pid:
            record(db, year, 'sect_officer_appointed', pid, f'Appointed {post} of sect #{sect}')


def choose_candidate(db, seed, sect, year, elector, options, incumbent):
    """Choose candidate.

    Parameters: db, seed, sect, year, elector, options, incumbent.
    """
    pid, _, loyalty, learning, _, _, _ = elector
    scores = []
    for entry in options:
        candidate, realm, standing, comprehension, rank, merit, mastery = entry
        trust = db.execute(
            'SELECT trust,resentment FROM relationships WHERE actor=? AND target=?', (pid, candidate)).fetchone()
        regard = (trust[0] - trust[1]) // 4 if trust else 0
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='personal_judgments'"
        ).fetchone():
            from mandate_sim.society import beliefs
            rep, _ = beliefs.reputation(db, pid, candidate, year)
            regard += rep
        variation = rng_for(seed, 'sect-election', sect, year, pid, candidate).randrange(9)
        votes = realm * 12 + RANKS[rank] + min(25, merit // 2) + regard + \
            variation + standing // 8 + comprehension // 12 + mastery // 10
        continuity = loyalty // 10 if candidate == incumbent else 0
        votes += continuity + (8 if candidate == pid else 0)
        detail = f'realm {realm}, merit {merit}, regard {regard}, continuity {continuity}, variation {variation}'
        scores.append((votes, -candidate, candidate, detail))
    selected = max(scores)
    return selected[2], selected[3]


def elect(db, seed, sect, year, leader, people):
    """Elect.

    Parameters: db, seed, sect, year, leader, people.
    """
    candidates = sorted((member for member in people if member[0] == leader or member[1] >= 2 or member[5] >= 25),
                        key=lambda person: (-person[5], -person[1], person[0]))[:5]
    if len(candidates) < 2 or len(people) < 4:
        return leader
    available = set(_administration_slots(db, year, (member[0] for member in people)))
    electors = [member for member in people if member[0] in available][:18]
    if len(electors) < 4:
        return leader
    ballots = []
    tally = Counter()
    for elector in electors:
        vote, detail = choose_candidate(db, seed, sect, year, elector, candidates, leader)
        ballots.append((sect, year, elector[0], vote, detail))
        tally[vote] += 1
    winner = max(tally, key=lambda pid: (tally[pid], pid == leader, -pid))
    db.execute('INSERT INTO sect_leadership_ballots VALUES(?,?,?,?,?,?)',
               (sect, year, leader, winner, 'term review', len(ballots)))
    for ballot in ballots:
        vote_id = db.execute('INSERT INTO sect_elector_votes VALUES(?,?,?,?,?)', ballot).lastrowid
        labor_capacity.record_service(db, year, ballot[2], 'sect administration', 'sect ballot', vote_id)
    if winner != leader:
        db.execute('UPDATE organizations SET leader=? WHERE id=?', (winner, sect))
        detail = f'Elected to lead sect #{sect} over person #{leader}'
        ev = record(db, year, 'sect_elected_leader', winner, detail)
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'").fetchone():
            town = db.execute('SELECT home FROM organizations WHERE id=?', (sect,)).fetchone()
            if town and town[0] is not None:
                from mandate_sim.society import news
                news.add_notice(db, year, town[0], 'sect affairs',
                                detail, event=ev, witness=winner, lifetime=5)
    return winner


def sponsorship(db, year, sect, town, doctrine):
    """Sponsorship.

    Parameters: db, year, sect, town, doctrine.
    """
    post = next((post for post, policy in POSTS.items() if policy == doctrine), None)
    if post is None or (sect + year) % 4:
        return
    official = db.execute('SELECT person FROM sect_offices WHERE sect=? AND post=? AND relieved IS NULL',
                          (sect, post)).fetchone()
    if not official:
        return
    if not _administration_slots(db, year, [official[0]]):
        return
    recipient = db.execute('''SELECT r.person FROM sect_responsibilities r JOIN people p ON p.id=r.person
        WHERE r.organization=? AND p.home=? AND p.death IS NULL AND r.rank IN ('initiate','disciple')
          AND NOT EXISTS (SELECT 1 FROM sect_sponsorships s WHERE s.sect=r.organization
              AND s.person=r.person AND s.year>=?-6)
        ORDER BY r.merit DESC,p.comprehension DESC,p.id LIMIT 1''', (sect, town, year)).fetchone()
    if not recipient:
        return
    amount = 5
    if not record_funds(db, sect, year, 'study sponsorship', -amount, recipient[0]):
        return
    pid = recipient[0]
    db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person) DO UPDATE
        SET amount=personal_savings.amount+excluded.amount''', (pid, amount))
    db.execute('INSERT INTO sect_sponsorships VALUES(?,?,?,?,?,?)',
               (sect, pid, year, post, amount, official[0]))
    labor_capacity.record_service(db, year, official[0], 'sect administration',
                                  'sect sponsorship', sect)
    record(db, year, 'sect_scholarship', pid, f'Office of {post} in sect #{sect} sponsored study')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    db = world.db
    db.execute('''UPDATE sect_offices SET relieved=? WHERE relieved IS NULL AND EXISTS (
        SELECT 1 FROM organizations o WHERE o.id=sect_offices.sect AND o.dissolved IS NOT NULL)''', (year,))
    seed = int(world.meta('seed'))
    for sect, town, leader, doctrine in db.execute('''SELECT
        o.id,
        o.home,
        o.leader,
        c.doctrine
    FROM organizations o
        JOIN sect_charters c ON c.organization=o.id JOIN people p ON p.id=o.leader
        WHERE o.kind='sect' AND o.dissolved IS NULL AND p.death IS NULL ORDER BY o.id''').fetchall():
        people = roster(db, sect, town, year)
        if (sect + year) % 9 == 0:
            leader = elect(db, seed, sect, year, leader, people)
        assign_posts(db, sect, year, leader, people)
        sponsorship(db, year, sect, town, doctrine)


def inspect(db, sect):
    """Inspect.

    Parameters: db, sect.
    """
    for post, pid, year in db.execute('''SELECT
        post,
        person,
        appointed
    FROM sect_offices
        WHERE sect=? AND relieved IS NULL ORDER BY post''', (sect,)):
        print(f'{post} | person #{pid} | appointed {year}')
    for year, prior, winner, count in db.execute('''SELECT
        year,
        incumbent,
        victor,
        votes
    FROM sect_leadership_ballots
        WHERE sect=? ORDER BY year DESC LIMIT 12''', (sect,)):
        print(f'Year {year} | prior leader #{prior} | elected #{winner} | {count} ballots')
