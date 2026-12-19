"""Town councils, public priorities and agreements between neighbors."""

from mandate_sim.world.civilization import record
from mandate_sim.institutions.elections import run
from mandate_sim.society.news import concern
from mandate_sim.institutions import petitions


SCHEMA = """
CREATE TABLE councils(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    leader INTEGER REFERENCES people(id), elected INTEGER, next_election INTEGER NOT NULL,
    policy TEXT NOT NULL CHECK(policy IN ('granaries','roads','clinics','workshops'))
);
CREATE TABLE council_terms(
    settlement INTEGER NOT NULL REFERENCES settlements(id), began INTEGER NOT NULL,
    leader INTEGER NOT NULL REFERENCES people(id), policy TEXT NOT NULL,
    PRIMARY KEY(settlement,began)
);
CREATE TABLE regional_relations(
    first INTEGER NOT NULL REFERENCES settlements(id), second INTEGER NOT NULL REFERENCES settlements(id),
    trust INTEGER NOT NULL CHECK(trust BETWEEN 0 AND 100), updated INTEGER NOT NULL,
    pact_since INTEGER, PRIMARY KEY(first,second), CHECK(first<second)
);
CREATE INDEX regional_relations_second ON regional_relations(second,first);
CREATE TABLE regional_pacts(
    first INTEGER NOT NULL REFERENCES settlements(id), second INTEGER NOT NULL REFERENCES settlements(id),
    began INTEGER NOT NULL, ended INTEGER,
    PRIMARY KEY(first,second,began), FOREIGN KEY(first,second) REFERENCES regional_relations(first,second)
);
CREATE TABLE food_shipments(
    year INTEGER NOT NULL, sender INTEGER NOT NULL REFERENCES settlements(id),
    recipient INTEGER NOT NULL REFERENCES settlements(id), units INTEGER NOT NULL CHECK(units>0),
    PRIMARY KEY(year,sender,recipient)
);
CREATE INDEX food_shipments_recipient ON food_shipments(recipient,year);
"""


def register_town(db, sid, year):
    """Register town.

    Parameters: db, sid, year.
    """
    db.execute('INSERT INTO councils VALUES(?,NULL,NULL,?,\'granaries\')', (sid, year))


def install(db, year):
    """Install.

    Parameters: db, year.
    """
    db.execute("INSERT INTO councils SELECT id,NULL,NULL,?,'granaries' FROM settlements", (year,))


def choose_policy(db, sid, year):
    """Choose policy.

    Parameters: db, sid, year.
    """
    population, reserve, tools, infrastructure = db.execute('''SELECT
        s.population,
        s.food,
        e.tools,
        e.infrastructure
    FROM settlements s JOIN settlement_economy e ON e.settlement=s.id WHERE s.id=?''', (sid,)).fetchone()
    food_pressure = db.execute('''SELECT coalesce(sum(shortage),0) FROM settlement_years
        WHERE settlement=? AND year>=?''', (sid, year - 4)).fetchone()[0]
    illness = db.execute('''SELECT coalesce(sum(new_cases),0) FROM health_years
        WHERE settlement=? AND year>=?''', (sid, year - 3)).fetchone()[0]
    if food_pressure > population // 8 or reserve < population // 12 or concern(db, sid, year):
        return 'granaries'
    requested = petitions.priority(db, sid, year)
    if requested:
        return requested
    if illness > population // 14:
        return 'clinics'
    if tools < population // 22:
        return 'workshops'
    return 'roads' if infrastructure >= 18 else 'granaries'


def elect(db, year, seed):
    """Elect.

    Parameters: db, year, seed.
    """
    for sid, former in db.execute('''SELECT
        c.settlement,
        c.leader
    FROM councils c
            LEFT JOIN people p ON p.id=c.leader
            WHERE c.next_election<=? OR p.death IS NOT NULL OR p.home<>c.settlement
            ORDER BY c.settlement''', (year,)).fetchall():
        candidate = run(db, sid, year, seed, former, choose_policy(db, sid, year))
        if not candidate:
            db.execute(
                'UPDATE councils SET leader=NULL,next_election=? WHERE settlement=?', (year + 1, sid))
            continue
        leader, policy = candidate
        motion = db.execute('''SELECT policy FROM civic_motions WHERE settlement=? AND passed=1
            AND binding_until>? ORDER BY year DESC LIMIT 1''', (sid, year)).fetchone()
        if motion:
            policy = motion[0]
        db.execute('UPDATE councils SET leader=?,elected=?,next_election=?,policy=? WHERE settlement=?',
                   (leader, year, year + 5, policy, sid))
        db.execute('INSERT OR REPLACE INTO council_terms VALUES(?,?,?,?)',
                   (sid, year, leader, policy))
        if leader != former:
            record(db, year, 'council_election', leader,
                   f'Chosen to lead settlement #{sid} with priority {policy}')
        else:
            record(db, year, 'council_term', leader,
                   f'New term in settlement #{sid} with priority {policy}')


def relations(db, year):
    """Relations.

    Parameters: db, year.
    """
    db.execute('''INSERT OR IGNORE INTO regional_relations
        SELECT a.id,b.id,42,?,NULL FROM settlements a JOIN settlements b
        ON a.id<b.id AND ((a.x=b.x AND abs(a.y-b.y)=1) OR (a.y=b.y AND abs(a.x-b.x)=1))''', (year,))
    commerce = {}
    for sender, receiver, count in db.execute('''SELECT buyer,seller,count(*) FROM market_trades
                WHERE year=? GROUP BY buyer,seller UNION ALL
            SELECT sender,recipient,3 FROM food_shipments WHERE year=?''', (year, year)):
        pair = tuple(sorted((sender, receiver)))
        commerce[pair] = commerce.get(pair, 0) + count
    for first, second, trust, started, shortage in db.execute('''SELECT r.first,r.second,r.trust,r.pact_since,
            (a.shortage>0)+(b.shortage>0) FROM regional_relations r
            JOIN settlements a ON a.id=r.first JOIN settlements b ON b.id=r.second
            ORDER BY r.first,r.second''').fetchall():
        cooperation = commerce.get((first, second), 0)
        trust = max(0, min(100, trust + min(8, cooperation * 2) -
                    shortage * 2 - (not cooperation and not shortage)))
        if started is None and trust >= 62:
            started = year
            db.execute('INSERT INTO regional_pacts VALUES(?,?,?,NULL)', (first, second, year))
            record(db, year, 'regional_pact', None,
                   f'Settlements #{first} and #{second} ratified a cooperation pact')
        elif started is not None and trust < 34:
            db.execute('UPDATE regional_pacts SET ended=? WHERE first=? AND second=? AND began=?',
                       (year, first, second, started))
            started = None
            record(db, year, 'regional_pact_ended', None,
                   f'Settlements #{first} and #{second} ended their pact')
        db.execute('UPDATE regional_relations SET trust=?,updated=?,pact_since=? WHERE first=? AND second=?',
                   (trust, year, started, first, second))


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    row = db.execute('''SELECT
        s.name,
        c.leader,
        p.name,
        c.policy,
        c.next_election
    FROM councils c JOIN settlements s ON s.id=c.settlement
        LEFT JOIN people p ON p.id=c.leader WHERE c.settlement=?''', (sid,)).fetchone()
    if row is None:
        print('No such council.')
        return
    name, leader, person, policy, due = row
    print(f'{name} | policy {policy} | elections due {due}' +
          (f' | leader #{leader} {person}' if leader is not None else ' | seat vacant'))
    for peer, trust, started in db.execute('''SELECT CASE WHEN first=? THEN second ELSE first END,
            trust,pact_since FROM regional_relations WHERE first=? OR second=? ORDER BY 1''', (sid, sid, sid)):
        print(f'  Settlement #{peer} | trust {trust}/100' +
              (f' | pact since year {started}' if started is not None else ''))
    for began, holder, priority in db.execute('''SELECT
        began,
        leader,
        policy
    FROM council_terms WHERE settlement=?
            ORDER BY began DESC LIMIT 12''', (sid,)):
        print(f'  Year {began} | leader #{holder} | {priority}')
