"""Recorded local elections, distinct platforms, and bounded representative ballots."""

from dataclasses import dataclass

from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE municipal_elections(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    electorate INTEGER NOT NULL CHECK(electorate>0), winner INTEGER REFERENCES people(id),
    incumbent INTEGER REFERENCES people(id), platform TEXT, UNIQUE(settlement,year)
);
CREATE TABLE municipal_candidates(
    election INTEGER NOT NULL REFERENCES municipal_elections(id), person INTEGER NOT NULL REFERENCES people(id),
    platform TEXT NOT NULL, standing INTEGER NOT NULL, votes INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(election,person)
);
CREATE TABLE municipal_ballots(
    election INTEGER NOT NULL REFERENCES municipal_elections(id), voter INTEGER NOT NULL REFERENCES people(id),
    candidate INTEGER NOT NULL REFERENCES people(id), priority TEXT NOT NULL, score INTEGER NOT NULL,
    PRIMARY KEY(election,voter), FOREIGN KEY(election,candidate) REFERENCES municipal_candidates(election,person)
);
"""


PLATFORM_BY_TRADE = {
    'farmer': 'granaries', 'miner': 'workshops', 'artisan': 'workshops',
    'merchant': 'roads', 'healer': 'clinics', 'scribe': 'roads',
}


@dataclass(frozen=True)
class Nominee:
    """Nominee data and behavior."""
    pid: int
    policy: str
    standing: int
    loyalty: int
    comprehension: int
    incumbent: bool


def nominate(db, sid, year, current, preferred):
    """Nominate.

    Parameters: db, sid, year, current, preferred.
    """
    nominees = db.execute('''SELECT p.id,f.profession,p.loyalty,p.comprehension,coalesce(n.reputation,50),
        p.ambition,coalesce(a.literacy,0)
        FROM people p JOIN professions f ON f.person=p.id LEFT JOIN npc_state n ON n.person=p.id
        LEFT JOIN academic_profiles a ON a.person=p.id
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 26 AND 75
          AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
        ORDER BY p.id=? DESC,p.loyalty+p.comprehension+p.ambition+coalesce(n.reputation,50)
          +12*EXISTS (SELECT 1 FROM memberships m WHERE m.person=p.id) DESC,p.id LIMIT 5''',
                          (sid, year, current or 0)).fetchall()
    return [
        Nominee(pid, preferred if pid == current or ambition >= 85 else PLATFORM_BY_TRADE[trade],
                standing + literacy // 7, loyalty, comprehension, pid == current)
        for pid, trade, loyalty, comprehension, standing, ambition, literacy in nominees
    ]


def electors(db, sid, year, seed, cap):
    """Electors.

    Parameters: db, sid, year, seed, cap.
    """
    return db.execute('''SELECT
        p.id,
        f.profession,
        p.loyalty,
        p.comprehension
    FROM people p JOIN professions f ON f.person=p.id WHERE p.home=? AND p.death IS NULL
        AND ?-p.birth>=18 AND NOT EXISTS (
            SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
        ORDER BY (p.id*12397+?)%100003,p.id LIMIT ?''', (sid, year, seed % 100003, cap)).fetchall()


def score(db, sid, year, seed, nominee, voter, priority, loyalty, knowledge):
    """Score.

    Parameters: db, sid, year, seed, nominee, voter, priority, loyalty, knowledge.
    """
    if nominee.pid == voter:
        return 112
    relation = db.execute('''SELECT
        trust,
        resentment
    FROM relationships WHERE actor=? AND target=?''',
                          (voter, nominee.pid)).fetchone()
    confidence = (relation[0] - relation[1]) // 8 if relation else 0
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='personal_judgments'"
    ).fetchone():
        from mandate_sim.society import beliefs
        rep, _ = beliefs.reputation(db, voter, nominee.pid, year)
        confidence += rep
    odds = rng_for(seed, 'municipal-vote', sid, year, voter, nominee.pid).randrange(12)
    return (nominee.standing // 3 + nominee.loyalty // 10 + nominee.comprehension // 11 + confidence + odds +
            (20 if nominee.policy == priority else 0) +
            (loyalty // 16 if nominee.incumbent else knowledge // 24))


def run(db, sid, year, seed, former, preferred):
    """Run.

    Parameters: db, sid, year, seed, former, preferred.
    """
    choices = nominate(db, sid, year, former, preferred)
    if not choices:
        return None
    population = db.execute('SELECT population FROM settlements WHERE id=?', (sid,)).fetchone()[0]
    voters = electors(db, sid, year, seed + year * 32783, max(5, min(35, population // 15)))
    if not voters:
        return choices[0].pid, choices[0].policy
    eid = db.execute('INSERT INTO municipal_elections(settlement,year,electorate,incumbent) VALUES(?,?,?,?)',
                     (sid, year, len(voters), former)).lastrowid
    db.executemany('INSERT INTO municipal_candidates(election,person,platform,standing) VALUES(?,?,?,?)',
                   ((eid, item.pid, item.policy, item.standing) for item in choices))
    counts = {item.pid: 0 for item in choices}
    for voter, trade, loyalty, comprehension in voters:
        priority = preferred if loyalty >= 75 else PLATFORM_BY_TRADE[trade]
        ranked = [(score(db, sid, year, seed, option, voter, priority, loyalty, comprehension), option.pid)
                  for option in choices]
        value, selected = max(ranked, key=lambda row: (row[0], -row[1]))
        counts[selected] += 1
        db.execute('INSERT INTO municipal_ballots VALUES(?,?,?,?,?)',
                   (eid, voter, selected, priority, value))
    db.executemany('UPDATE municipal_candidates SET votes=? WHERE election=? AND person=?',
                   ((count, eid, pid) for pid, count in counts.items()))
    winner = max(choices, key=lambda option: (counts[option.pid], option.standing, -option.pid))
    db.execute('UPDATE municipal_elections SET winner=?,platform=? WHERE id=?',
               (winner.pid, winner.policy, eid))
    return winner.pid, winner.policy


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for eid, year, electorate, winner, platform in db.execute('''SELECT
        id,
        year,
        electorate,
        winner,
        platform
    FROM municipal_elections WHERE settlement=? ORDER BY year DESC LIMIT 10''', (sid,)):
        print(
            f'Election #{eid} in year {year} | representative ballots {electorate} | winner #{winner} | {platform}')
        for pid, name, proposal, votes in db.execute('''SELECT
            p.id,
            p.name,
            c.platform,
            c.votes
        FROM municipal_candidates c
            JOIN people p ON p.id=c.person WHERE c.election=? ORDER BY c.votes DESC,c.standing DESC,p.id''', (eid,)):
            print(f'  #{pid} {name} | {proposal} | {votes} votes')
