"""Council mediation, restitution, and enforceable local settlements."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.institutions import case_law
from mandate_sim.institutions import civic_rooms
from mandate_sim.economy import labor_capacity


SCHEMA = """
CREATE TABLE civil_cases(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    event INTEGER NOT NULL UNIQUE REFERENCES events(id),
    claimant INTEGER NOT NULL REFERENCES people(id), respondent INTEGER NOT NULL REFERENCES people(id),
    opened INTEGER NOT NULL, due INTEGER NOT NULL,
    resolved INTEGER, mediator INTEGER REFERENCES people(id),
    verdict TEXT CHECK(verdict IN ('settled','liable','dismissed','withdrawn')),
    assessment INTEGER, award INTEGER NOT NULL DEFAULT 0 CHECK(award>=0),
    collected INTEGER NOT NULL DEFAULT 0 CHECK(collected>=0 AND collected<=award),
    CHECK(claimant<>respondent),
    CHECK((resolved IS NULL AND verdict IS NULL) OR (resolved IS NOT NULL AND verdict IS NOT NULL))
);
CREATE INDEX cases_due ON civil_cases(due,settlement,id) WHERE resolved IS NULL;
CREATE INDEX cases_by_claimant ON civil_cases(claimant,opened);
CREATE INDEX cases_by_respondent ON civil_cases(respondent,opened);
CREATE TABLE restitution_payments(
    case_id INTEGER NOT NULL REFERENCES civil_cases(id), year INTEGER NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>0), PRIMARY KEY(case_id,year)
);
"""


@dataclass(frozen=True)
class Party:
    """Party data and behavior."""
    pid: int
    home: int
    alive: bool
    ambition: int
    loyalty: int
    trust: int
    resentment: int


def party(db, pid, other):
    """Party.

    Parameters: db, pid, other.
    """
    row = db.execute('''SELECT p.id,p.home,p.death IS NULL,p.ambition,p.loyalty,
            coalesce(r.trust,40),coalesce(r.resentment,0)
        FROM people p LEFT JOIN relationships r ON r.actor=p.id AND r.target=?
        WHERE p.id=?''', (other, pid)).fetchone()
    return Party(*row)


def can_hear(db, settlement, home):
    """Can hear.

    Parameters: db, settlement, home.
    """
    if settlement == home:
        return True
    if home is None:
        return False
    return db.execute('''SELECT 1 FROM regional_relations
        WHERE first=? AND second=? AND pact_since IS NOT NULL''',
                      tuple(sorted((settlement, home)))).fetchone() is not None


def submit(db, year):
    """Submit.

    Parameters: db, year.
    """
    claims = db.execute('''SELECT
        e.id,
        d.target,
        d.actor,
        p.home,
        r.resentment,
        c.leader
    FROM events e JOIN decisions d ON d.event=e.id JOIN people p ON p.id=d.target
        JOIN relationships r ON r.actor=d.target AND r.target=d.actor
        JOIN councils c ON c.settlement=p.home
        WHERE e.year=? AND e.kind='betrayal' AND p.death IS NULL
          AND r.resentment>=42 AND c.leader IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM civil_cases x WHERE x.event=e.id)
        ORDER BY e.id''', (year,)).fetchall()
    for event, complainant, respondent, home, resentment, _ in claims:
        if not can_hear(db, home, party(db, respondent, complainant).home):
            continue
        opened = db.execute('''INSERT INTO civil_cases(settlement,event,claimant,respondent,opened,due)
            VALUES(?,?,?,?,?,?)''', (home, event, complainant, respondent, year, year + 1)).lastrowid
        record(db, year, 'case_filed', complainant,
               f'Filed case #{opened} about event #{event} in settlement #{home}')


def mediator_for(db, sid, claimant, respondent, year):
    """Mediator for.

    Parameters: db, sid, claimant, respondent, year.
    """
    candidates = db.execute('''SELECT
        p.id,
        p.comprehension,
        n.reputation
    FROM councils c JOIN people p ON p.home=c.settlement
        LEFT JOIN npc_state n ON n.person=p.id
        WHERE c.settlement=? AND p.death IS NULL AND ?-p.birth>=25 AND p.id NOT IN (?,?)
            AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
        ORDER BY p.id=c.leader DESC,p.loyalty+p.comprehension DESC,p.id''',
                            (sid, year, claimant, respondent)).fetchall()
    available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                             'civic deliberation', 12)
    if not available:
        return None
    mediator = available[0]
    return next(row for row in candidates if row[0] == mediator)


def reputation(db, pid, amount, year):
    """Reputation.

    Parameters: db, pid, amount, year.
    """
    db.execute('''INSERT INTO npc_state(person,goal,reputation,decisions,last_year)
        VALUES(?,'live_quietly',max(0,min(100,50+?)),0,?)
        ON CONFLICT(person) DO UPDATE SET reputation=max(0,min(100,npc_state.reputation+?))''',
               (pid, amount, year, amount))


def settle_relationship(db, first, second, amount):
    """Settle relationship.

    Parameters: db, first, second, amount.
    """
    db.execute('''UPDATE relationships SET resentment=max(0,resentment-?),
        trust=min(100,trust+?) WHERE (actor=? AND target=?) OR (actor=? AND target=?)''',
               (amount, max(2, amount // 3), first, second, second, first))


def deliberate(db, year):
    """Deliberate.

    Parameters: db, year.
    """
    for cid, home, claimant, respondent, opened, event in db.execute('''SELECT
        id,
        settlement,
        claimant,
        respondent,
        opened,
        event
    FROM civil_cases WHERE resolved IS NULL AND due<=?
        ORDER BY due,id''', (year,)).fetchall():
        claim = party(db, claimant, respondent)
        defense = party(db, respondent, claimant)
        if not claim.alive or not defense.alive:
            resolve(db, year, cid, claimant, respondent, None, 'withdrawn', None, 0)
            continue
        mediator = mediator_for(db, home, claimant, respondent, year) if (
            can_hear(db, home, claim.home) and can_hear(db, home, defense.home)) else None
        if mediator is None:
            if year - opened >= 4:
                resolve(db, year, cid, claimant, respondent, None, 'dismissed', None, 0)
            else:
                db.execute('UPDATE civil_cases SET due=? WHERE id=?', (year + 1, cid))
            continue
        room = civic_rooms.reserve(db, home, year, 'hearing', cid, claimant)
        if room is None:
            if year - opened >= 4:
                resolve(db, year, cid, claimant, respondent, None, 'dismissed', None, 0)
            else:
                db.execute('UPDATE civil_cases SET due=? WHERE id=?', (year + 1, cid))
            continue
        mediator_id, comprehension, reputation_score = mediator
        evidence = db.execute('SELECT id FROM decisions WHERE event=? AND actor=? AND target=?',
                              (event, respondent, claimant)).fetchone()
        adjustment, citations = case_law.consult(db, cid, home, event, year)
        case_law.cite(db, cid, citations)
        assessment = (51 if evidence else 0) + comprehension // 6 + \
            (reputation_score or 50) // 10 + adjustment
        willingness = claim.trust + defense.trust + claim.loyalty + defense.loyalty - claim.resentment
        if willingness >= 117:
            resolve(db, year, cid, claimant, respondent, mediator_id, 'settled', assessment, 3)
            settle_relationship(db, claimant, respondent, 20)
        elif assessment >= 65:
            resolve(db, year, cid, claimant, respondent, mediator_id,
                    'liable', assessment, 4 + claim.resentment // 18)
            reputation(db, respondent, -4, year)
        else:
            resolve(db, year, cid, claimant, respondent, mediator_id, 'dismissed', assessment, 0)
        labor_capacity.record_service(
            db, year, mediator_id, 'civic deliberation', 'civil case', cid)
        civic_rooms.finish(db, room)


def resolve(db, year, cid, claimant, respondent, mediator, verdict, assessment, award):
    """Resolve.

    Parameters: db, year, cid, claimant, respondent, mediator, verdict, assessment, award.
    """
    db.execute('''UPDATE civil_cases SET resolved=?,mediator=?,verdict=?,assessment=?,award=?
        WHERE id=?''', (year, mediator, verdict, assessment, award, cid))
    ev = record(db, year, 'case_resolved', claimant,
                f'Case #{cid} with person #{respondent} {verdict}; award {award} coins')
    if ev and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='personal_evidence'").fetchone():
        from mandate_sim.society import beliefs
        if verdict == 'liable':
            beliefs.observe(db, year, claimant, respondent, 'reliability', ev, -35, 90, 'direct')
        elif verdict == 'settled':
            beliefs.observe(db, year, claimant, respondent, 'reliability', ev, 20, 85, 'direct')
            beliefs.observe(db, year, respondent, claimant, 'reliability', ev, 20, 85, 'direct')


def household_balance(db, pid):
    """Household balance.

    Parameters: db, pid.
    """
    return db.execute('''SELECT
        h.id,
        h.savings
    FROM household_members m
        JOIN households h ON h.id=m.household WHERE m.person=? AND m.departed IS NULL
        AND m.role='partner' AND h.dissolved IS NULL''', (pid,)).fetchone()


def debit(db, pid, claimant, wanted):
    """Debit.

    Parameters: db, pid, claimant, wanted.
    """
    source = household_balance(db, pid)
    receiver = household_balance(db, claimant)
    if source and (receiver is None or receiver[0] != source[0]):
        hid, balance = source
        taken = min(wanted, balance)
        db.execute('UPDATE households SET savings=savings-? WHERE id=?', (taken, hid))
        return taken
    wallet = db.execute('SELECT amount FROM personal_savings WHERE person=?', (pid,)).fetchone()
    if not wallet:
        return 0
    taken = min(wanted, wallet[0])
    db.execute('UPDATE personal_savings SET amount=amount-? WHERE person=?', (taken, pid))
    return taken


def collect(db, year):
    """Collect.

    Parameters: db, year.
    """
    for cid, claimant, respondent, remaining in db.execute('''SELECT c.id,c.claimant,c.respondent,c.award-c.collected
        FROM civil_cases c JOIN people a ON a.id=c.claimant JOIN people b ON b.id=c.respondent
        WHERE c.award>c.collected AND c.resolved>=? AND a.death IS NULL AND b.death IS NULL
        AND NOT EXISTS (SELECT 1 FROM legal_appeals r WHERE r.case_id=c.id AND r.decided IS NULL)
        ORDER BY c.resolved,c.id''', (year - 8,)).fetchall():
        amount = debit(db, respondent, claimant, remaining)
        if not amount:
            continue
        db.execute('''INSERT INTO personal_savings(person,amount) VALUES(?,?)
            ON CONFLICT(person) DO UPDATE SET amount=personal_savings.amount+excluded.amount''', (claimant, amount))
        db.execute('INSERT INTO restitution_payments VALUES(?,?,?)', (cid, year, amount))
        db.execute('UPDATE civil_cases SET collected=collected+? WHERE id=?', (amount, cid))
        record(db, year, 'restitution_paid', claimant, f'Received {amount} coins under case #{cid}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    from mandate_sim.institutions.appeals import decide, filing

    deliberate(db, year)
    decide(db, year)
    filing(db, year)
    collect(db, year)
    submit(db, year)
    case_law.publish(db, year)


def inspect(db, sid=None):
    """Inspect.

    Parameters: db, sid.
    """
    for cid, home, claimant, respondent, opened, verdict, award, collected in db.execute('''SELECT
        id,
        settlement,
        claimant,
        respondent,
        opened,
        verdict,
        award,
        collected
    FROM civil_cases
        WHERE (? IS NULL OR settlement=?) ORDER BY opened DESC,id DESC LIMIT 40''', (sid, sid)):
        print(f'Case #{cid} | settlement #{home} | #{claimant} / #{respondent} | filed {opened} '
              f'| {verdict or "pending"} | restitution {collected}/{award}')
