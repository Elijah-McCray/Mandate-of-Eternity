"""Individual diplomats, negotiated proposals, and accountable trust changes."""

from mandate_sim.world.civilization import record
from mandate_sim.economy.roads import between
from mandate_sim.society.society import rng_for
from mandate_sim.economy import labor_capacity


SCHEMA = """
CREATE TABLE diplomatic_missions(
    id INTEGER PRIMARY KEY, origin INTEGER NOT NULL REFERENCES settlements(id),
    destination INTEGER NOT NULL REFERENCES settlements(id), envoy INTEGER NOT NULL REFERENCES people(id),
    proposed INTEGER NOT NULL, hearing INTEGER NOT NULL, proposal TEXT NOT NULL,
    completed INTEGER, outcome TEXT CHECK(outcome IN ('accepted','declined','withdrawn')),
    terms INTEGER NOT NULL CHECK(terms>=0), CHECK(origin<>destination)
);
CREATE UNIQUE INDEX envoy_on_mission ON diplomatic_missions(envoy) WHERE completed IS NULL;
CREATE UNIQUE INDEX mission_between_neighbors ON diplomatic_missions(origin,destination) WHERE completed IS NULL;
CREATE TABLE diplomatic_notes(
    mission INTEGER PRIMARY KEY REFERENCES diplomatic_missions(id), year INTEGER NOT NULL,
    representative INTEGER REFERENCES people(id), merit INTEGER NOT NULL,
    trust_before INTEGER NOT NULL, trust_after INTEGER NOT NULL, response TEXT NOT NULL
);
"""


def choose_envoy(db, origin, year):
    """Choose envoy.

    Parameters: db, origin, year.
    """
    return db.execute('''SELECT p.id,p.comprehension,p.loyalty,coalesce(n.reputation,50)
        FROM people p LEFT JOIN npc_state n ON n.person=p.id LEFT JOIN academic_profiles a ON a.person=p.id
        WHERE p.home=? AND p.death IS NULL AND p.birth BETWEEN ?-68 AND ?-24 AND p.loyalty>=52
          AND NOT EXISTS (SELECT 1 FROM diplomatic_missions m WHERE m.envoy=p.id AND m.completed IS NULL)
          AND NOT EXISTS (SELECT 1 FROM councils c WHERE c.leader=p.id)
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY p.comprehension+p.loyalty+coalesce(n.reputation,50)+coalesce(a.literacy,0)/3 DESC,p.id LIMIT 1''',
                      (origin, year, year)).fetchone()


def proposals(db, year):
    """Proposals.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        r.first,
        r.second,
        r.trust,
        r.pact_since,
        a.shortage,
        b.shortage,
        e.treasury,
        f.treasury,
        d.condition,
        d.crossing
    FROM regional_relations r JOIN settlements a ON a.id=r.first JOIN settlements b ON b.id=r.second
        JOIN settlement_economy e ON e.settlement=a.id JOIN settlement_economy f ON f.settlement=b.id
        JOIN roads d ON d.first=r.first AND d.second=r.second
        WHERE r.trust>=28 AND d.blocked_until<? AND d.condition>=30 AND (r.first+r.second+?)%9=0
          AND NOT EXISTS (SELECT 1 FROM diplomatic_missions m WHERE
                ((m.origin=r.first AND m.destination=r.second) OR (m.origin=r.second AND m.destination=r.first))
                AND (m.completed IS NULL OR m.completed>=?-6))
        ORDER BY r.first,r.second''', (year, year, year)).fetchall()
    for first, second, trust, pact, short_a, short_b, funds_a, funds_b, road, crossing in rows:
        if short_a > short_b:
            origin, destination = first, second
            proposal = 'mutual relief'
        elif short_b > short_a:
            origin, destination = second, first
            proposal = 'mutual relief'
        else:
            origin, destination = (first, second) if funds_a >= funds_b else (second, first)
            proposal = 'bridges' if crossing == 'ford' and road < 65 else 'cooperation' if pact is None else 'safe passage'
        if trust >= 95 and proposal == 'safe passage':
            continue
        envoy = choose_envoy(db, origin, year)
        if not envoy:
            continue
        if not labor_capacity.service_slots(db, year, [envoy[0]], 'diplomatic service', 4):
            continue
        terms = 3 if proposal == 'mutual relief' else 4 if proposal == 'safe passage' else 7
        paid = db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                          (terms, origin, terms)).rowcount
        if not paid:
            continue
        mission = db.execute('''INSERT INTO diplomatic_missions(origin,destination,envoy,proposed,hearing,proposal,terms)
            VALUES(?,?,?,?,?,?,?)''', (origin, destination, envoy[0], year, year + 1, proposal, terms)).lastrowid
        labor_capacity.record_service(
            db, year, envoy[0], 'diplomatic service', 'mission', mission, paid=True)
        record(db, year, 'envoy_dispatched',
               envoy[0], f'Mission #{mission} carried a {proposal} proposal to #{destination}')


def reception(db, year, destination):
    """Reception.

    Parameters: db, year, destination.
    """
    return db.execute('''SELECT
        p.id,
        p.loyalty,
        p.comprehension,
        c.policy,
        s.shortage
    FROM councils c
        JOIN people p ON p.id=c.leader JOIN settlements s ON s.id=c.settlement
        WHERE c.settlement=? AND p.death IS NULL AND ?-p.birth>=24 AND p.home=s.id''',
                      (destination, year)).fetchone()


def conclude(db, year, mission, origin, destination, envoy, representative, merit, trust, impact, terms, outcome):
    """Conclude.

    Parameters: db, year, mission, origin, destination, envoy, representative, merit, trust, impact, terms, outcome.
    """
    updated = max(0, min(100, trust + impact))
    treasury = destination if outcome == 'accepted' else origin
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (terms, treasury))
    db.execute('UPDATE regional_relations SET trust=?,updated=? WHERE first=? AND second=?',
               (updated, year, *sorted((origin, destination))))
    db.execute('UPDATE diplomatic_missions SET completed=?,outcome=? WHERE id=?',
               (year, outcome, mission))
    db.execute('INSERT INTO diplomatic_notes VALUES(?,?,?,?,?,?,?)',
               (mission, year, representative, merit, trust, updated, outcome))
    detail = f'Diplomatic mission #{mission} {outcome} at settlement #{destination}; trust {trust} to {updated}'
    ev = record(db, year, 'envoy_' + outcome, envoy, detail)
    if outcome in ('accepted', 'rejected') and db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'"
    ).fetchone():
        from mandate_sim.society import news
        news.add_notice(db, year, origin, 'government', detail, event=ev, witness=envoy, lifetime=5)
        if destination != origin:
            news.add_notice(db, year, destination, 'government', detail,
                            event=None, witness=representative, lifetime=5)


def hear(world, year):
    """Hear.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    upcoming = db.execute('''SELECT
        m.id,
        m.origin,
        m.destination,
        m.envoy,
        m.proposed,
        m.proposal,
        m.terms,
        p.home,
        p.death,
        p.comprehension,
        p.loyalty,
        r.trust
    FROM diplomatic_missions m JOIN people p ON p.id=m.envoy JOIN regional_relations r
           ON r.first=min(m.origin,m.destination) AND r.second=max(m.origin,m.destination)
        WHERE m.completed IS NULL AND m.hearing<=? ORDER BY m.id''', (year,)).fetchall()
    for mission, origin, destination, envoy, started, proposal, terms, home, death, skill, loyalty, trust in upcoming:
        road = between(db, origin, destination)
        host = reception(db, year, destination)
        if host and not labor_capacity.service_slots(db, year, [host[0]], 'diplomatic service', 4):
            host = None
        if death is not None or home != origin:
            conclude(db, year, mission, origin, destination,
                     envoy, None, 0, trust, 0, terms, 'withdrawn')
            continue
        if not host or not road or road.blocked_until >= year:
            if year - started >= 3:
                conclude(db, year, mission, origin, destination,
                         envoy, None, 0, trust, 0, terms, 'withdrawn')
            else:
                db.execute('UPDATE diplomatic_missions SET hearing=? WHERE id=?', (year + 1, mission))
            continue
        representative, host_loyalty, host_skill, policy, shortage = host
        roll = rng_for(seed, 'envoy', mission, envoy, year).randint(-14, 14)
        merit = skill // 4 + loyalty // 6 + trust // 3 + host_loyalty // 14 + host_skill // 15 + roll
        if proposal == 'bridges' and policy == 'roads':
            merit += 11
        if proposal == 'mutual relief' and shortage:
            merit -= 12
        accepted = merit >= 44
        impact = max(3, min(14, (merit - 38) // 3)) if accepted else -2
        conclude(db, year, mission, origin, destination, envoy, representative, merit, trust, impact, terms,
                 'accepted' if accepted else 'declined')
        labor_capacity.record_service(db, year, representative, 'diplomatic service',
                                      'mission hearing', mission)


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    hear(world, year)
    proposals(world.db, year)


def inspect(db, sid=None):
    """Inspect.

    Parameters: db, sid.
    """
    for mission, origin, target, envoy, year, issue, outcome, merit, trust in db.execute('''SELECT
        m.id,
        m.origin,
        m.destination,
        m.envoy,
        m.proposed,
        m.proposal,
        m.outcome,
        n.merit,
        n.trust_after
    FROM diplomatic_missions m
        LEFT JOIN diplomatic_notes n ON n.mission=m.id WHERE (? IS NULL OR m.origin=? OR m.destination=?)
        ORDER BY m.proposed DESC,m.id DESC LIMIT 35''', (sid, sid, sid)):
        print(f'Mission #{mission} | envoy #{envoy} | #{origin} to #{target} | {issue} | sent {year}' +
              (f' | {outcome}, merit {merit}, trust {trust}' if outcome else ' | awaiting reception'))
