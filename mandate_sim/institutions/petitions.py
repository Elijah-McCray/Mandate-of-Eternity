"""Resident petitions and time-limited council responses to local needs."""

from mandate_sim.world.civilization import record
from mandate_sim.world import provenance
from mandate_sim.economy import labor_capacity
from mandate_sim.institutions import civic_rooms

SCHEMA = """
CREATE TABLE resident_petitions(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    sponsor INTEGER NOT NULL REFERENCES people(id), policy TEXT NOT NULL
        CHECK(policy IN ('granaries','roads','clinics','workshops')),
    filed INTEGER NOT NULL, review_year INTEGER NOT NULL,
    evidence INTEGER NOT NULL CHECK(evidence>=0), decided INTEGER,
    response TEXT CHECK(response IN ('accepted','declined','expired')),
    effective_until INTEGER, reviewer INTEGER REFERENCES people(id),
    filed_event INTEGER REFERENCES events(id), response_event INTEGER REFERENCES events(id),
    CHECK((decided IS NULL)=(response IS NULL))
);
CREATE UNIQUE INDEX pending_petition ON resident_petitions(settlement,policy) WHERE decided IS NULL;
CREATE TABLE petition_signatures(
    petition INTEGER NOT NULL REFERENCES resident_petitions(id),
    person INTEGER NOT NULL REFERENCES people(id), support INTEGER NOT NULL CHECK(support BETWEEN 0 AND 100),
    PRIMARY KEY(petition,person)
);
CREATE INDEX petition_responses ON resident_petitions(settlement,effective_until) WHERE response='accepted';
CREATE TABLE petition_implementations(
    petition INTEGER PRIMARY KEY REFERENCES resident_petitions(id), year INTEGER NOT NULL,
    previous_policy TEXT NOT NULL, applied INTEGER NOT NULL CHECK(applied IN (0,1)), reason TEXT NOT NULL
);
"""

TRADE_POLICY = {'farmer': 'granaries', 'miner': 'workshops', 'artisan': 'workshops',
                'merchant': 'roads', 'healer': 'clinics', 'scribe': 'roads'}


def needs(db, sid, year):
    """Needs.

    Parameters: db, sid, year.
    """
    row = db.execute('''SELECT s.population,s.food,e.tools,e.infrastructure,
        coalesce((SELECT sum(new_cases) FROM health_years WHERE settlement=s.id AND year>=?),0),
        coalesce((SELECT sum(shortage) FROM settlement_years WHERE settlement=s.id AND year>=?),0)
        FROM settlements s JOIN settlement_economy e ON e.settlement=s.id WHERE s.id=?''',
                     (year - 2, year - 2, sid)).fetchone()
    if not row:
        return {}
    people, food, tools, roads, illness, shortage = row
    scale = max(1, people // 20)
    return {'granaries': min(100, shortage * 12 // scale + max(0, scale - food) * 20 // scale),
            'clinics': min(100, illness * 12 // scale),
            'workshops': min(100, max(0, people // 22 - tools) * 50 // scale),
            'roads': min(100, max(0, 24 - roads) * 3)}


def file_petitions(db, year):
    """File petitions.

    Parameters: db, year.
    """
    for (sid,) in db.execute('SELECT id FROM settlements ORDER BY id').fetchall():
        pressures = needs(db, sid, year)
        if not pressures:
            continue
        for policy, pressure in sorted(pressures.items(), key=lambda item: (-item[1], item[0])):
            if pressure < 45:
                continue
            prior = db.execute('''SELECT 1 FROM resident_petitions WHERE settlement=? AND policy=?
                AND (decided IS NULL OR decided>=?) LIMIT 1''', (sid, policy, year - 3)).fetchone()
            if prior:
                continue
            residents = db.execute('''SELECT
                p.id,
                f.profession,
                p.loyalty,
                p.comprehension
            FROM people p JOIN professions f ON f.person=p.id WHERE p.home=? AND p.death IS NULL
                AND ?-p.birth>=18 AND NOT EXISTS(SELECT 1 FROM expedition_members x
                    WHERE x.person=p.id AND x.released IS NULL)
                ORDER BY p.comprehension+p.loyalty DESC,p.id LIMIT 16''', (sid, year)).fetchall()
            supporters = []
            for pid, trade, loyalty, knowledge in residents:
                support = min(100, pressure // 2 + knowledge // 5 + loyalty // 8 +
                              (15 if TRADE_POLICY.get(trade) == policy else 0))
                if support >= 55:
                    supporters.append((pid, support))
            if len(supporters) < 3:
                continue
            supporters.sort(key=lambda item: (-item[1], item[0]))
            available = labor_capacity.service_slots(db, year, [item[0] for item in supporters],
                                                     'civic deliberation', 12)
            if not available:
                continue
            sponsor = available[0]
            pid = db.execute('''INSERT INTO resident_petitions(settlement,sponsor,policy,filed,review_year,evidence)
                VALUES(?,?,?,?,?,?)''', (sid, sponsor, policy, year, year + 1, pressure)).lastrowid
            db.executemany('INSERT INTO petition_signatures VALUES(?,?,?)',
                           ((pid, person, support) for person, support in supporters))
            event = record(db, year, 'petition_filed', sponsor,
                           f'Petition #{pid} requested {policy} in settlement #{sid}')
            db.execute('UPDATE resident_petitions SET filed_event=? WHERE id=?', (event, pid))
            labor_capacity.record_service(
                db, year, sponsor, 'civic deliberation', 'petition filing', pid)


def review(db, year):
    """Review.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT p.id,p.settlement,p.sponsor,p.policy,p.evidence,p.filed,c.leader,
        l.death,l.home,(SELECT count(*) FROM petition_signatures s JOIN people x ON x.id=s.person
            WHERE s.petition=p.id AND x.death IS NULL AND x.home=p.settlement)
        FROM resident_petitions p JOIN councils c ON c.settlement=p.settlement
        LEFT JOIN people l ON l.id=c.leader WHERE p.decided IS NULL AND p.review_year<=?
        ORDER BY p.review_year,p.id''', (year,)).fetchall()
    for identity, sid, sponsor, policy, evidence, filed, leader, death, home, signatures in rows:
        available = (labor_capacity.service_slots(db, year, [leader], 'civic deliberation', 12)
                     if leader is not None and death is None and home == sid else [])
        if leader is None or death is not None or home != sid or not available:
            if year - filed < 4:
                db.execute('UPDATE resident_petitions SET review_year=? WHERE id=?',
                           (year + 1, identity))
                continue
            response = 'expired'
            leader = None
        elif signatures < 2:
            response = 'expired'
        else:
            room = civic_rooms.reserve(db, sid, year, 'petition', identity, sponsor)
            if room is None:
                if year - filed < 4:
                    db.execute('UPDATE resident_petitions SET review_year=? WHERE id=?',
                               (year + 1, identity))
                    continue
                response = 'expired'
            else:
                civic_rooms.finish(db, room)
                current = needs(db, sid, year).get(policy, 0)
                response = 'accepted' if current >= 35 and evidence + \
                    min(20, signatures * 2) >= 65 else 'declined'
        until = year + 3 if response == 'accepted' else None
        db.execute('''UPDATE resident_petitions SET decided=?,response=?,effective_until=?,reviewer=?
            WHERE id=?''', (year, response, until, leader, identity))
        if leader is not None and response in ('accepted', 'declined'):
            labor_capacity.record_service(
                db, year, leader, 'civic deliberation', 'petition review', identity)
        if response == 'accepted':
            old = db.execute('SELECT policy FROM councils WHERE settlement=?', (sid,)).fetchone()[0]
            binding = db.execute('''SELECT 1 FROM civic_motions WHERE settlement=? AND passed=1
                AND binding_until>? LIMIT 1''', (sid, year)).fetchone()
            emergency = needs(db, sid, year).get('granaries', 0) >= 75 and policy != 'granaries'
            reason = 'binding motion' if binding else 'food emergency' if emergency else 'petition accepted'
            applied = int(not binding and not emergency)
            if applied:
                db.execute('UPDATE councils SET policy=? WHERE settlement=?', (policy, sid))
                db.execute(
                    'UPDATE npc_state SET reputation=min(100,reputation+2) WHERE person=?', (sponsor,))
            db.execute('INSERT INTO petition_implementations VALUES(?,?,?,?,?)',
                       (identity, year, old, applied, reason))
        filed_event = db.execute(
            'SELECT filed_event FROM resident_petitions WHERE id=?', (identity,)).fetchone()[0]
        event = provenance.record_after(db, year, 'petition_' + response, sponsor,
                                        f'Council response to petition #{identity}: {response}', ((filed_event, 'council review'),))
        db.execute('UPDATE resident_petitions SET response_event=? WHERE id=?', (event, identity))
        if response == 'accepted' and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'"
        ).fetchone():
            from mandate_sim.society import news
            news.add_notice(db, year, sid, 'government',
                            f'Petition #{identity} accepted ({policy})',
                            event=event, witness=leader, lifetime=5)


def priority(db, sid, year):
    """Priority.

    Parameters: db, sid, year.
    """
    row = db.execute('''SELECT policy FROM resident_petitions WHERE settlement=? AND response='accepted'
        AND effective_until>? ORDER BY decided DESC,evidence DESC,id DESC LIMIT 1''', (sid, year)).fetchone()
    if row:
        policy = row[0]
        if needs(db, sid, year).get(policy, 0) >= 30:
            return policy
    return None


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    review(db, year)
    file_petitions(db, year)


def inspect(db, sid, page=1):
    """Inspect.

    Parameters: db, sid, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT p.id,p.sponsor,p.policy,p.filed,p.response,p.effective_until,
        (SELECT count(*) FROM petition_signatures s WHERE s.petition=p.id)
        FROM resident_petitions p WHERE p.settlement=? ORDER BY p.filed DESC,p.id DESC
        LIMIT 15 OFFSET ?''', (sid, (page - 1) * 15)).fetchall()
    for identity, sponsor, policy, filed, response, until, count in rows:
        print(f'#{identity} {policy} | filed {filed} | sponsor #{sponsor} | {count} signatures '
              f'| {response or "pending"} | until {until or "-"}')
        decision = db.execute('SELECT applied,reason FROM petition_implementations WHERE petition=?',
                              (identity,)).fetchone()
        if decision:
            print(f'  Policy {"applied" if decision[0] else "held"}: {decision[1]}')
