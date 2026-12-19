"""Regional leagues with constituent towns, deliberation, and a shared treasury."""

from collections import defaultdict, deque

from mandate_sim.world.civilization import record
from mandate_sim.economy import labor_capacity


SCHEMA = """
CREATE TABLE federations(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, seat INTEGER NOT NULL REFERENCES settlements(id),
    founded INTEGER NOT NULL, dissolved INTEGER, treasury INTEGER NOT NULL DEFAULT 0 CHECK(treasury>=0),
    mandate TEXT NOT NULL CHECK(mandate IN ('relief','works','commerce'))
);
CREATE TABLE federation_members(
    federation INTEGER NOT NULL REFERENCES federations(id), settlement INTEGER NOT NULL REFERENCES settlements(id),
    joined INTEGER NOT NULL, left INTEGER, PRIMARY KEY(federation,settlement,joined)
);
CREATE UNIQUE INDEX member_of_league ON federation_members(settlement) WHERE left IS NULL;
CREATE INDEX league_active_members ON federation_members(federation,settlement) WHERE left IS NULL;
CREATE TABLE federation_sessions(
    federation INTEGER NOT NULL REFERENCES federations(id), year INTEGER NOT NULL,
    seat INTEGER NOT NULL REFERENCES settlements(id), mandate TEXT NOT NULL,
    relief_votes INTEGER NOT NULL, works_votes INTEGER NOT NULL, commerce_votes INTEGER NOT NULL,
    PRIMARY KEY(federation,year)
);
CREATE TABLE federal_transfers(
    federation INTEGER NOT NULL REFERENCES federations(id), settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, kind TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
    PRIMARY KEY(federation,settlement,year,kind)
);
"""


def map_pacts(db):
    """Map pacts.

    Parameters: db.
    """
    pacts = defaultdict(dict)
    for first, second, trust in db.execute('''SELECT
        first,
        second,
        trust
    FROM regional_relations
        WHERE pact_since IS NOT NULL AND trust>=54 ORDER BY first,second'''):
        pacts[first][second] = trust
        pacts[second][first] = trust
    return pacts


def components(pacts, eligible, minimum):
    """Components.

    Parameters: pacts, eligible, minimum.
    """
    remaining = set(eligible)
    while remaining:
        origin = min(remaining)
        group = []
        queue = deque([origin])
        remaining.remove(origin)
        while queue:
            member = queue.popleft()
            group.append(member)
            for neighbor, trust in sorted(pacts.get(member, {}).items()):
                if trust >= minimum and neighbor in remaining:
                    remaining.remove(neighbor)
                    queue.append(neighbor)
        yield group


def active(db):
    """Active.

    Parameters: db.
    """
    members = defaultdict(set)
    for league, town in db.execute('''SELECT
        federation,
        settlement
    FROM federation_members
        WHERE left IS NULL ORDER BY federation,settlement'''):
        members[league].add(town)
    return members


def found(db, year, pacts, members):
    """Found.

    Parameters: db, year, pacts, members.
    """
    if year < 12:
        return
    attached = {member for group in members.values() for member in group}
    eligible = {
        sid: (name, pop, cohesion)
        for sid, name, pop, cohesion in db.execute('''SELECT
            s.id,
            s.name,
            s.population,
            k.cohesion
        FROM settlements s JOIN settlement_cohesion k ON k.settlement=s.id JOIN councils c ON c.settlement=s.id
            WHERE s.population>=85 AND c.leader IS NOT NULL AND k.cohesion>=38''')
        if sid not in attached
    }
    for group in components(pacts, eligible, 66):
        if len(group) < 3:
            continue
        seat = max(group, key=lambda sid: (
            sum(pacts[sid].get(peer, 0) for peer in group), eligible[sid][1], -sid))
        name = eligible[seat][0].split(' (', 1)[0] + ' League'
        league = db.execute('''INSERT INTO federations(name,seat,founded,mandate)
            VALUES(?,?,?,'commerce')''', (name, seat, year)).lastrowid
        db.executemany('INSERT INTO federation_members VALUES(?,?,?,NULL)',
                       ((league, sid, year) for sid in sorted(group)))
        members[league].update(group)
        detail = f'{name} #{league} formed with {len(group)} towns'
        ev = record(db, year, 'federation_founded', None, detail)
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'").fetchone():
            from mandate_sim.society import news
            news.add_notice(db, year, seat, 'government', detail, event=ev, lifetime=7)


def reevaluate(db, year, pacts, members):
    """Reevaluate.

    Parameters: db, year, pacts, members.
    """
    departures = []
    for league, group in members.items():
        for town in sorted(group):
            if not any(pacts[town].get(peer, 0) >= 57 for peer in group if peer != town):
                departures.append((league, town))
    for league, town in departures:
        db.execute('UPDATE federation_members SET left=? WHERE federation=? AND settlement=? AND left IS NULL',
                   (year, league, town))
        members[league].discard(town)
        record(db, year, 'federation_withdrawal', None,
               f'Settlement #{town} withdrew from league #{league}')
    for league, group in list(members.items()):
        if len(group) >= 2:
            continue
        seat, balance = db.execute(
            'SELECT seat,treasury FROM federations WHERE id=?', (league,)).fetchone()
        remaining = min(group) if group else seat
        db.execute('UPDATE federations SET dissolved=?,treasury=0 WHERE id=?', (year, league))
        db.execute('UPDATE federation_members SET left=? WHERE federation=? AND left IS NULL', (year, league))
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                   (balance, remaining))
        del members[league]
        detail = f'League #{league} dissolved'
        ev = record(db, year, 'federation_dissolved', None, detail)
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'").fetchone():
            from mandate_sim.society import news
            news.add_notice(db, year, seat, 'government', detail, event=ev, lifetime=6)


def admit(db, year, pacts, members):
    """Admit.

    Parameters: db, year, pacts, members.
    """
    attached = {town for group in members.values() for town in group}
    for town, cohesion in db.execute('''SELECT
        s.id,
        k.cohesion
    FROM settlements s
        JOIN settlement_cohesion k ON k.settlement=s.id WHERE s.population>=85 AND s.shortage=0
        ORDER BY s.id'''):
        if town in attached or cohesion < 45 or (town + year) % 4:
            continue
        bids = []
        for league, group in members.items():
            ties = [trust for neighbor, trust in pacts.get(
                town, {}).items() if neighbor in group and trust >= 69]
            if ties:
                bids.append((sum(ties), league))
        if bids:
            _, league = max(bids, key=lambda choice: (choice[0], -choice[1]))
            db.execute('INSERT INTO federation_members VALUES(?,?,?,NULL)', (league, town, year))
            members[league].add(town)
            attached.add(town)
            record(db, year, 'federation_admission', None,
                   f'Settlement #{town} joined league #{league}')


def summaries(db, league):
    """Summaries.

    Parameters: db, league.
    """
    return db.execute('''SELECT
        s.id,
        s.population,
        s.shortage,
        c.policy,
        e.treasury,
        e.infrastructure
    FROM federation_members m JOIN settlements s ON s.id=m.settlement
        JOIN councils c ON c.settlement=s.id JOIN settlement_economy e ON e.settlement=s.id
        WHERE m.federation=? AND m.left IS NULL ORDER BY s.id''', (league,)).fetchall()


def deliberate(db, year, league, seat, members):
    """Deliberate.

    Parameters: db, year, league, seat, members.
    """
    leader = db.execute('SELECT leader FROM councils WHERE settlement=?', (seat,)).fetchone()
    if not leader or not labor_capacity.service_slots(db, year, [leader[0]], 'regional administration', 4):
        return
    votes = {'relief': 0, 'works': 0, 'commerce': 0}
    for sid, population, shortage, policy, _, infrastructure in members:
        if shortage or policy == 'clinics':
            votes['relief'] += 1
        elif infrastructure < 36 or policy == 'granaries':
            votes['works'] += 1
        else:
            votes['commerce'] += 1
    mandate = max(votes, key=votes.get)
    if not any(member[0] == seat for member in members):
        seat = max(members, key=lambda town: (town[1], -town[0]))[0]
    db.execute('UPDATE federations SET seat=?,mandate=? WHERE id=?', (seat, mandate, league))
    db.execute('INSERT INTO federation_sessions VALUES(?,?,?,?,?,?,?)',
               (league, year, seat, mandate, votes['relief'], votes['works'], votes['commerce']))
    labor_capacity.record_service(db, year, leader[0], 'regional administration',
                                  'federation session', league)
    record(db, year, 'federal_session', None,
           f'League #{league} selected {mandate} for its next session term')


def move_funds(db, league, town, year, kind, amount):
    """Move funds.

    Parameters: db, league, town, year, kind, amount.
    """
    if amount <= 0:
        return
    debit = amount if kind == 'dues' else -amount
    db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (debit, town))
    db.execute('UPDATE federations SET treasury=treasury+? WHERE id=?', (debit, league))
    db.execute('INSERT INTO federal_transfers VALUES(?,?,?,?,?)',
               (league, town, year, kind, amount))


def budget(db, year, league, members):
    """Budget.

    Parameters: db, year, league, members.
    """
    for town, population, shortage, _, funds, _ in members:
        if not shortage:
            move_funds(db, league, town, year, 'dues', max(0, min(funds // 18, population // 60)))
    treasury, mandate = db.execute(
        'SELECT treasury,mandate FROM federations WHERE id=?', (league,)).fetchone()
    ranked = sorted(members, key=lambda row: (-row[2], row[4], row[0]))
    for town, population, shortage, policy, funds, works in ranked:
        if treasury < 4:
            break
        if shortage and mandate == 'relief':
            amount = min(treasury, max(2, shortage // 8))
            move_funds(db, league, town, year, 'relief', amount)
        elif mandate == 'works' and works < 30 and not shortage and funds < population // 8:
            amount = min(treasury, max(3, population // 90))
            move_funds(db, league, town, year, 'works grant', amount)
        elif mandate == 'commerce' and policy == 'roads' and funds < population // 12:
            amount = min(treasury, max(3, population // 100))
            move_funds(db, league, town, year, 'trade grant', amount)
        else:
            continue
        treasury -= amount


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    pacts = map_pacts(db)
    members = active(db)
    reevaluate(db, year, pacts, members)
    found(db, year, pacts, members)
    admit(db, year, pacts, members)
    for league, seat in db.execute('SELECT id,seat FROM federations WHERE dissolved IS NULL ORDER BY id').fetchall():
        region = summaries(db, league)
        if (league + year) % 4 == 0 or not any(member[0] == seat for member in region):
            deliberate(db, year, league, seat, region)
        budget(db, year, league, region)


def inspect(db, requested=None):
    """Inspect.

    Parameters: db, requested.
    """
    for identity, name, seat, year, closed, money, mandate in db.execute('''SELECT
        id,
        name,
        seat,
        founded,
        dissolved,
        treasury,
        mandate
    FROM federations WHERE (? IS NULL OR id=?) ORDER BY founded DESC,id DESC LIMIT 25''',
                                                                         (requested, requested)):
        print(f'League #{identity} {name} | seat #{seat} | formed {year} | treasury {money:,} | priority {mandate}' +
              (f' | dissolved {closed}' if closed is not None else ''))
        if requested is not None:
            for town, joined, left in db.execute('''SELECT
                settlement,
                joined,
                left
            FROM federation_members
                WHERE federation=? ORDER BY joined,settlement''', (identity,)):
                print(f'  Settlement #{town} | joined {joined}' +
                      (f' | left {left}' if left is not None else ''))
            for year, town, kind, amount in db.execute('''SELECT
                year,
                settlement,
                kind,
                amount
            FROM federal_transfers
                WHERE federation=? ORDER BY year DESC,settlement LIMIT 25''', (identity,)):
                print(f'  Year {year} | settlement #{town} | {kind} | {amount} coins')
