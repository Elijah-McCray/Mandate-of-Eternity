"""Town political blocs, delegate platforms, and enforceable budget decisions."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.economy import labor_capacity


SCHEMA = """
CREATE TABLE civic_blocs(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), name TEXT NOT NULL,
    platform TEXT NOT NULL, founded INTEGER NOT NULL, founder INTEGER NOT NULL REFERENCES people(id),
    leader INTEGER NOT NULL REFERENCES people(id), influence INTEGER NOT NULL DEFAULT 50,
    dissolved INTEGER, CHECK(influence BETWEEN 0 AND 100)
);
CREATE UNIQUE INDEX civic_platforms ON civic_blocs(settlement,platform) WHERE dissolved IS NULL;
CREATE TABLE bloc_members(
    bloc INTEGER NOT NULL REFERENCES civic_blocs(id), person INTEGER NOT NULL REFERENCES people(id),
    joined INTEGER NOT NULL, departed INTEGER, loyalty INTEGER NOT NULL CHECK(loyalty BETWEEN 0 AND 100),
    PRIMARY KEY(bloc,person,joined)
);
CREATE UNIQUE INDEX one_active_bloc ON bloc_members(person) WHERE departed IS NULL;
CREATE INDEX bloc_active_roster ON bloc_members(bloc,loyalty DESC,person) WHERE departed IS NULL;
CREATE TABLE civic_motions(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    sponsor INTEGER NOT NULL REFERENCES civic_blocs(id), year INTEGER NOT NULL,
    policy TEXT NOT NULL, grants INTEGER NOT NULL CHECK(grants>=0),
    passed INTEGER NOT NULL CHECK(passed IN (0,1)),
    supporting INTEGER NOT NULL, opposed INTEGER NOT NULL, binding_until INTEGER,
    UNIQUE(settlement,year)
);
CREATE INDEX civic_motions_by_town ON civic_motions(settlement,year DESC);
CREATE TABLE motion_votes(
    motion INTEGER NOT NULL REFERENCES civic_motions(id), bloc INTEGER NOT NULL REFERENCES civic_blocs(id),
    support INTEGER NOT NULL CHECK(support IN (0,1)), weight INTEGER NOT NULL CHECK(weight>0),
    rationale TEXT NOT NULL, PRIMARY KEY(motion,bloc)
);
CREATE TABLE platform_outcomes(
    motion INTEGER PRIMARY KEY REFERENCES civic_motions(id), year INTEGER NOT NULL,
    comparison INTEGER NOT NULL, result TEXT NOT NULL CHECK(result IN ('improvement','mixed','setback'))
);
"""


@dataclass(frozen=True)
class Platform:
    """Platform data and behavior."""
    name: str
    trade: tuple
    narrative: str


PLATFORMS = {
    'granaries': Platform('Reserve Association', ('farmer',), 'secure food and emergency reserve'),
    'roads': Platform('Market Delegates', ('merchant', 'scribe'), 'keep roads and markets open'),
    'clinics': Platform('Care Forum', ('healer',), 'maintain health and relief services'),
    'workshops': Platform('Craft Coalition', ('artisan', 'miner'), 'invest in local production'),
}


def members(db, sid, policy, year, count):
    """Members.

    Parameters: db, sid, policy, year, count.
    """
    trades = PLATFORMS[policy].trade
    return db.execute(f'''SELECT p.id,p.loyalty,p.comprehension FROM people p
        JOIN professions f ON f.person=p.id WHERE p.home=? AND p.death IS NULL AND p.birth BETWEEN ?-69 AND ?-24
          AND f.profession IN ({",".join("?" for _ in trades)})
          AND NOT EXISTS (SELECT 1 FROM bloc_members m WHERE m.person=p.id AND m.departed IS NULL)
        ORDER BY p.loyalty+2*p.comprehension+f.qualified*9 DESC,p.id LIMIT ?''',
                      (sid, year, year, *trades, count)).fetchall()


def spawn(db, year):
    """Spawn.

    Parameters: db, year.
    """
    for sid, pop, priority in db.execute('''SELECT
        s.id,
        s.population,
        c.policy
    FROM settlements s
        JOIN councils c ON c.settlement=s.id WHERE s.population>=110 AND c.leader IS NOT NULL
        AND (s.id+?)%4=0 ORDER BY s.id''', (year,)).fetchall():
        used = {entry[0] for entry in db.execute(
            'SELECT platform FROM civic_blocs WHERE settlement=? AND dissolved IS NULL', (sid,))}
        for policy in sorted(PLATFORMS, key=lambda key: key != priority):
            if policy in used:
                continue
            roster = members(db, sid, policy, year, min(8, max(3, pop // 120)))
            if len(roster) < 3:
                continue
            available = labor_capacity.service_slots(db, year, [row[0] for row in roster],
                                                     'civic deliberation', 12)
            if not available:
                continue
            founder = available[0]
            name = PLATFORMS[policy].name
            bloc = db.execute('''INSERT INTO civic_blocs(settlement,name,platform,founded,founder,leader)
                VALUES(?,?,?,?,?,?)''', (sid, name, policy, year, founder, founder)).lastrowid
            db.executemany('INSERT INTO bloc_members VALUES(?,?,?,NULL,?)',
                           ((bloc, pid, year, min(100, (loyalty + skill) // 2 + 10)) for pid, loyalty, skill in roster))
            labor_capacity.record_service(
                db, year, founder, 'civic deliberation', 'bloc founding', bloc)
            record(db, year, 'bloc_founded', founder, f'{name} #{bloc} began in settlement #{sid}')
            break


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    db.execute('''UPDATE bloc_members SET departed=? WHERE departed IS NULL AND EXISTS (
        SELECT 1 FROM people p JOIN civic_blocs c ON c.id=bloc_members.bloc
        WHERE p.id=bloc_members.person AND (p.death IS NOT NULL OR p.home<>c.settlement OR c.dissolved IS NOT NULL)
    )''', (year,))
    for bid, sid, leader, policy, influence in db.execute('''SELECT
        id,
        settlement,
        leader,
        platform,
        influence
    FROM civic_blocs WHERE dissolved IS NULL ORDER BY id''').fetchall():
        active = db.execute('SELECT person FROM bloc_members WHERE bloc=? AND departed IS NULL ORDER BY loyalty DESC,person',
                            (bid,)).fetchall()
        if not active:
            db.execute('UPDATE civic_blocs SET dissolved=? WHERE id=?', (year, bid))
            record(db, year, 'bloc_dissolved', leader, f'Bloc #{bid} ended')
            continue
        if (leader,) not in active:
            db.execute('UPDATE civic_blocs SET leader=? WHERE id=?', (active[0][0], bid))
            record(db, year, 'bloc_succession', active[0][0], f'Took leadership of bloc #{bid}')
        if (bid + year) % 3 == 0 and len(active) < min(60, 8 + influence // 2):
            roster = members(db, sid, policy, year, 2)
            db.executemany('INSERT INTO bloc_members VALUES(?,?,?,NULL,?)',
                           ((bid, pid, year, min(100, (loyalty + skill) // 2)) for pid, loyalty, skill in roster))


def local_needs(db, sid, year):
    """Local needs.

    Parameters: db, sid, year.
    """
    population, food, shortage, tools, works, revenue = db.execute('''SELECT
        s.population,
        s.food,
        s.shortage,
        e.tools,
        e.infrastructure,
        e.treasury
    FROM settlements s JOIN settlement_economy e ON e.settlement=s.id
        WHERE s.id=?''', (sid,)).fetchone()
    cases = db.execute('''SELECT coalesce(sum(new_cases),0) FROM health_years WHERE settlement=? AND year>=?''',
                       (sid, year - 2)).fetchone()[0]
    roads = db.execute(
        '''SELECT coalesce(avg(condition),50) FROM roads WHERE first=? OR second=?''', (sid, sid)).fetchone()[0]
    shortage_need = min(50, shortage * 150 // max(1, population)) + \
        max(0, 20 - food * 100 // max(1, population))
    return {
        'granaries': shortage_need,
        'clinics': min(60, cases * 120 // max(1, population)),
        'workshops': max(0, 31 - tools * 140 // max(1, population)) + max(0, 34 - works) // 2,
        'roads': max(0, 55 - int(roads)),
    }, revenue, population


def floor_vote(db, year, seed, sid, blocs):
    """Floor vote.

    Parameters: db, year, seed, sid, blocs.
    """
    available = set(labor_capacity.service_slots(db, year, [row[1] for row in blocs],
                                                 'civic deliberation', 12))
    blocs = [row for row in blocs if row[1] in available]
    needs, revenue, _ = local_needs(db, sid, year)
    if revenue < 8 or len(blocs) < 2:
        return
    sponsor = max(blocs, key=lambda row: (needs[row[2]] + row[3] // 3, -row[0]))
    identity, leader, policy, _, _ = sponsor
    budget = min(24, max(4, revenue // 10))
    ballots = []
    for bloc, pid, alignment, influence, roster in blocs:
        rng = rng_for(seed, 'civic-motion', sid, year, bloc)
        merit = needs[policy] - needs[alignment] + rng.randint(-8, 8)
        support = alignment == policy or merit >= 9
        weight = max(1, min(8, roster // 4 + influence // 30))
        reason = 'platform' if alignment == policy else (
            'urgent local need' if support else 'different spending priority')
        ballots.append((bloc, support, weight, reason))
    favor = sum(weight for _, yes, weight, _ in ballots if yes)
    against = sum(weight for _, yes, weight, _ in ballots if not yes)
    passed = favor > against
    spent = commit_grant(db, sid, policy, budget) if passed else 0
    motion = db.execute('''INSERT INTO civic_motions(settlement,sponsor,year,policy,grants,passed,supporting,opposed,binding_until)
        VALUES(?,?,?,?,?,?,?,?,?)''', (sid, identity, year, policy, spent, passed, favor, against,
                                       year + 3 if passed else None)).lastrowid
    db.executemany('INSERT INTO motion_votes VALUES(?,?,?,?,?)',
                   ((motion, *data) for data in ballots))
    for bloc, pid, _, _, _ in blocs:
        labor_capacity.record_service(
            db, year, pid, 'civic deliberation', f'motion vote:{bloc}', motion)
    if passed:
        db.execute('UPDATE councils SET policy=? WHERE settlement=?', (policy, sid))
        db.execute('UPDATE civic_blocs SET influence=min(100,influence+6) WHERE id=?', (identity,))
    else:
        db.execute('UPDATE civic_blocs SET influence=max(0,influence-3) WHERE id=?', (identity,))
    record(db, year, 'civic_motion_passed' if passed else 'civic_motion_failed', leader,
           f'Motion #{motion} in settlement #{sid} for {policy}: {favor}–{against}')


def commit_grant(db, sid, policy, budget):
    """Commit grant.

    Parameters: db, sid, policy, budget.
    """
    if policy == 'granaries':
        donor = db.execute('''SELECT s.id,s.food-s.population/3 FROM settlements s JOIN roads r
            ON r.first=min(s.id,?) AND r.second=max(s.id,?)
            WHERE s.shortage=0 AND s.food>s.population/3 AND r.condition>=32
            ORDER BY s.food-s.population/3 DESC,s.id LIMIT 1''', (sid, sid)).fetchone()
        if not donor:
            return 0
        budget = min(budget, donor[1])
        db.execute('UPDATE settlements SET food=food-? WHERE id=?', (budget, donor[0]))
        db.execute('UPDATE settlements SET food=food+? WHERE id=?', (budget, sid))
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                   (budget, donor[0]))
    elif policy == 'clinics':
        available = db.execute(
            "SELECT stock FROM herb_patches WHERE settlement=? AND herb='silverleaf'", (sid,)).fetchone()
        budget = min(budget, available[0] // 2) if available else 0
        if not budget:
            return 0
        db.execute(
            "UPDATE herb_patches SET stock=stock-? WHERE settlement=? AND herb='silverleaf'", (budget * 2, sid))
        db.execute('UPDATE medicine_stock SET doses=doses+?,prepared=prepared+? WHERE settlement=?',
                   (budget, budget, sid))
    elif policy == 'roads':
        route = db.execute('''SELECT
            first,
            second,
            condition
        FROM roads WHERE (first=? OR second=?) AND condition<100
            ORDER BY condition,first,second LIMIT 1''', (sid, sid)).fetchone()
        if not route:
            return 0
        budget = min(budget, 100 - route[2])
        db.execute('UPDATE roads SET condition=condition+? WHERE first=? AND second=?',
                   (budget, *route[:2]))
    else:
        ore = db.execute('SELECT ore FROM settlement_economy WHERE settlement=?',
                         (sid,)).fetchone()[0]
        budget = min(budget, ore // 2)
        if not budget:
            return 0
        db.execute('UPDATE settlement_economy SET ore=ore-?,tools=tools+? WHERE settlement=?',
                   (budget * 2, budget, sid))
    db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (budget, sid))
    return budget


def assess(db, year):
    """Assess.

    Parameters: db, year.
    """
    for motion, sid, policy in db.execute('''SELECT
        m.id,
        m.settlement,
        m.policy
    FROM civic_motions m
        WHERE m.passed=1 AND m.binding_until=? AND NOT EXISTS (
            SELECT 1 FROM platform_outcomes o WHERE o.motion=m.id)''', (year,)).fetchall():
        requirements, _, _ = local_needs(db, sid, year)
        comparison = requirements[policy]
        result = 'improvement' if comparison <= 12 else 'setback' if comparison >= 31 else 'mixed'
        db.execute('INSERT INTO platform_outcomes VALUES(?,?,?,?)',
                   (motion, year, comparison, result))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    db = world.db
    maintain(db, year)
    spawn(db, year)
    assess(db, year)
    roster = {}
    for sid, bid, leader, policy, standing, active in db.execute('''SELECT b.settlement,b.id,b.leader,b.platform,
        b.influence,count(m.person) FROM civic_blocs b JOIN bloc_members m ON m.bloc=b.id AND m.departed IS NULL
        WHERE b.dissolved IS NULL AND (b.settlement+?)%3=0 GROUP BY b.id ORDER BY b.settlement,b.id''', (year,)):
        roster.setdefault(sid, []).append((bid, leader, policy, standing, active))
    seed = int(world.meta('seed'))
    for sid, blocs in roster.items():
        floor_vote(db, year, seed, sid, blocs)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for bid, name, policy, leader, standing, founded in db.execute('''SELECT
        id,
        name,
        platform,
        leader,
        influence,
        founded
    FROM civic_blocs WHERE settlement=? AND dissolved IS NULL ORDER BY influence DESC,id''', (sid,)):
        print(
            f'Bloc #{bid} | {name} | {policy} | leader #{leader} | influence {standing} | founded {founded}')
    for mid, year, policy, passed, support, opposition, budget, result in db.execute('''SELECT
        m.id,
        m.year,
        m.policy,
        m.passed,
        m.supporting,
        m.opposed,
        m.grants,
        p.result
    FROM civic_motions m LEFT JOIN platform_outcomes p ON p.motion=m.id
        WHERE m.settlement=? ORDER BY m.year DESC LIMIT 15''', (sid,)):
        print(f'Motion #{mid} | year {year} | {policy} | {"passed" if passed else "failed"} {support}–{opposition}'
              f' | grant {budget} coins' + (f' | {result}' if result else ''))
