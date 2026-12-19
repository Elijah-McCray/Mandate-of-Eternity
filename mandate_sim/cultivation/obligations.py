"""Local reserve gifts, enforceable repayment terms and bilateral trust."""

from mandate_sim.runtime import scheduler
from mandate_sim.society.society import edge_for, update_edge
from mandate_sim.world.civilization import record
from mandate_sim.world.rules import get
from mandate_sim.cultivation import energy


SCHEMA = """
CREATE TABLE spiritual_obligations(
    id INTEGER PRIMARY KEY,
    provider INTEGER NOT NULL REFERENCES people(id),
    beneficiary INTEGER NOT NULL REFERENCES people(id),
    site INTEGER NOT NULL REFERENCES settlements(id),
    granted INTEGER NOT NULL,
    due INTEGER NOT NULL,
    expires INTEGER NOT NULL,
    principal INTEGER NOT NULL CHECK(principal>0),
    repaid INTEGER NOT NULL DEFAULT 0 CHECK(repaid BETWEEN 0 AND principal),
    status TEXT NOT NULL CHECK(status IN ('open','gift','repaid','forgiven','default','released')),
    settled INTEGER,
    wake INTEGER UNIQUE REFERENCES scheduled_events(id),
    reason TEXT NOT NULL,
    CHECK(provider<>beneficiary),
    CHECK(due>granted AND expires>=due),
    CHECK((status='open')=(settled IS NULL))
);
CREATE UNIQUE INDEX one_active_borrower ON spiritual_obligations(beneficiary) WHERE status='open';
CREATE INDEX lender_history ON spiritual_obligations(provider,granted DESC);
CREATE INDEX borrower_history ON spiritual_obligations(beneficiary,granted DESC);
CREATE TABLE reserve_transfers(
    id INTEGER PRIMARY KEY,
    obligation INTEGER NOT NULL REFERENCES spiritual_obligations(id),
    year INTEGER NOT NULL,
    giver INTEGER NOT NULL,
    outlet TEXT NOT NULL,
    recipient INTEGER NOT NULL,
    inlet TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>0),
    FOREIGN KEY(giver,outlet) REFERENCES qi_channels(person,channel),
    FOREIGN KEY(recipient,inlet) REFERENCES qi_channels(person,channel),
    CHECK(giver<>recipient)
);
CREATE INDEX obligation_transfers ON reserve_transfers(obligation,id);
CREATE TABLE repayment_history(
    id INTEGER PRIMARY KEY,
    obligation INTEGER NOT NULL REFERENCES spiritual_obligations(id),
    year INTEGER NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>=0),
    outstanding INTEGER NOT NULL CHECK(outstanding>=0),
    result TEXT NOT NULL
);
CREATE INDEX repayment_by_obligation ON repayment_history(obligation,id);
"""


def available(db, person, floor):
    """Available.

    Parameters: db, person, floor.
    """
    return db.execute("""
        SELECT channel,reserve-? AS free FROM qi_channels
        WHERE person=? AND injury<15 AND reserve>? ORDER BY free DESC,channel
    """, (floor, person, floor)).fetchall()


def space(db, person):
    """Space.

    Parameters: db, person.
    """
    rows = db.execute("""SELECT
        q.channel,
        q.depth,
        p.realm,
        q.reserve
    FROM qi_channels q JOIN people p ON p.id=q.person
        WHERE q.person=? AND q.injury<15 ORDER BY q.channel
    """, (person,)).fetchall()
    capacity = [(name, energy.limit(db, person, name, depth, realm) - stock)
                for name, depth, realm, stock in rows]
    return sorted((item for item in capacity if item[1] > 0), key=lambda item: (-item[1], item[0]))


def transfer(db, identity, year, giver, receiver, requested, floor):
    """Transfer.

    Parameters: db, identity, year, giver, receiver, requested, floor.
    """
    if requested <= 0 or giver == receiver:
        return 0
    present = db.execute("""
        SELECT 1 FROM people a JOIN people b ON a.home=b.home
        WHERE a.id=? AND b.id=? AND a.death IS NULL AND b.death IS NULL
        AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person IN (a.id,b.id))
        AND NOT EXISTS(SELECT 1 FROM illness_episodes WHERE person IN (a.id,b.id) AND resolved IS NULL)
    """, (giver, receiver)).fetchone()
    if not present:
        return 0
    outlets = iter(available(db, giver, floor))
    inlets = iter(space(db, receiver))
    sent = free = room = 0
    while sent < requested:
        if not free:
            outlet, free = next(outlets, (None, 0))
        if not room:
            inlet, room = next(inlets, (None, 0))
        amount = min(free, room, requested - sent)
        if not amount:
            break
        debit = energy.withdraw(db, giver, outlet, amount, floor)
        credit = energy.deposit(db, receiver, inlet, amount)
        if not debit or not credit:
            raise ValueError('Reserve transfer changed under settlement')
        db.execute("""
            INSERT INTO reserve_transfers(obligation,year,giver,outlet,recipient,inlet,amount)
            VALUES(?,?,?,?,?,?,?)
        """, (identity, year, giver, outlet, receiver, inlet, amount))
        sent += amount
        free -= amount
        room -= amount
    return sent


def schedule_payment(db, identity, year, due):
    """Schedule payment.

    Parameters: db, identity, year, due.
    """
    event = scheduler.schedule(
        db, kind='reserve_payment', subject_type='obligation', subject_id=identity,
        phase=20, due_tick=scheduler.year_tick(due), created_tick=scheduler.year_tick(year),
        dedupe_key=f'payment:{identity}:{due}',
    )
    db.execute('UPDATE spiritual_obligations SET wake=? WHERE id=?', (event, identity))


def regard(db, actor, other, year, trust, resentment):
    """Regard.

    Parameters: db, actor, other, year, trust, resentment.
    """
    edge = edge_for(db, actor, other)
    edge[0] = max(0, min(100, edge[0] + trust))
    edge[2] = max(0, min(100, edge[2] + resentment))
    edge[4] += 1
    update_edge(db, actor, other, edge, year)


def offer(db, year, lender, borrower, site, trust, affection, loyalty, need):
    """Offer.

    Parameters: db, year, lender, borrower, site, trust, affection, loyalty, need.
    """
    if need <= 0:
        return False
    spare = sum(stock for _, stock in available(db, lender, 12))
    room = sum(capacity for _, capacity in space(db, borrower))
    principal = min(spare, need, room, get(db, 'qi-support-limit'))
    if principal <= 0:
        return False
    gift = affection >= 75 and loyalty >= 65 and principal <= 6
    due = year + get(db, 'qi-repayment-years')
    expires = due + 2
    status = 'gift' if gift else 'open'
    reason = f'local reserve shortage {need}, trust {trust}, affection {affection}'
    db.execute('SAVEPOINT support_offer')
    try:
        identity = db.execute("""
            INSERT INTO spiritual_obligations(provider,beneficiary,site,granted,due,expires,
                principal,status,settled,reason) VALUES(?,?,?,?,?,?,?,?,?,?)
        """, (lender, borrower, site, year, due, expires, principal, status,
              year if gift else None, reason)).lastrowid
        sent = transfer(db, identity, year, lender, borrower, principal, 12)
        if sent != principal:
            db.execute('ROLLBACK TO support_offer')
            return False
        if not gift:
            schedule_payment(db, identity, year, due)
        regard(db, borrower, lender, year, 5 if gift else 2, -2)
        terms = 'gift' if gift else f'loan due {due}'
        record(db, year, 'spiritual_support', borrower,
               f'Received {principal} qi from #{lender} under {terms} #{identity}')
        record(db, year, 'reserve_granted', lender,
               f'Transferred {principal} qi to #{borrower} under {terms} #{identity}')
        return True
    except Exception:
        db.execute('ROLLBACK TO support_offer')
        raise
    finally:
        db.execute('RELEASE support_offer')


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    if not get(db, 'qi-support-limit'):
        return
    rows = db.execute("""
        SELECT r.actor,r.target,p.home,r.trust,r.affection,p.loyalty,
            (SELECT sum(reserve) FROM qi_channels WHERE person=q.id AND injury<15) AS stock,
            f.arrears,f.integrity
        FROM relationships r JOIN people p ON p.id=r.actor JOIN people q ON q.id=r.target
        JOIN foundation_structures f ON f.person=q.id
        WHERE p.death IS NULL AND q.death IS NULL AND p.home=q.home
            AND p.realm>0 AND q.realm>0 AND p.birth<=?-18 AND q.birth<=?-18
            AND r.trust>=60 AND r.affection>=40 AND r.resentment<25
            AND (f.arrears>0 OR f.integrity<60 OR f.phase<>'established')
            AND EXISTS(SELECT 1 FROM qi_channels WHERE person=p.id AND injury<15 AND reserve>12)
            AND NOT EXISTS(SELECT 1 FROM spiritual_obligations o
                WHERE o.beneficiary IN (p.id,q.id) AND (o.status='open' OR o.granted>?-4))
            AND NOT EXISTS(SELECT 1 FROM spiritual_obligations o
                WHERE o.provider=q.id AND o.status='open')
        ORDER BY f.arrears DESC,f.integrity,r.trust DESC,(p.id*61+?*131)%997,p.id,q.id
    """, (year, year, year, year)).fetchall()
    engaged = set()
    for provider, beneficiary, site, trust, affection, loyalty, stock, arrears, integrity in rows:
        if stock is None or provider in engaged or beneficiary in engaged:
            continue
        target = 6 + min(6, arrears * 2) + int(integrity < 40) * 3
        if offer(db, year, provider, beneficiary, site, trust, affection, loyalty, target - stock):
            engaged.update((provider, beneficiary))


def close(db, identity, year, status, note, *, dispatched=False):
    """Close.

    Parameters: db, identity, year, status, note, dispatched.
    """
    row = db.execute("""
        SELECT provider,beneficiary,wake,principal-repaid
        FROM spiritual_obligations WHERE id=? AND status='open'
    """, (identity,)).fetchone()
    if not row:
        return
    lender, borrower, wake, balance = row
    if not dispatched and wake:
        scheduler.cancel(db, wake)
    db.execute("""
        UPDATE spiritual_obligations SET settled=?,status=? WHERE id=?
    """, (year, status, identity))
    if status == 'repaid':
        regard(db, lender, borrower, year, 6, -3)
    elif status == 'default':
        regard(db, lender, borrower, year, -15, 12)
    elif status == 'forgiven':
        regard(db, borrower, lender, year, 9, -5)
    detail = f'Obligation #{identity} {status}, balance at closure {balance}: {note}'
    record(db, year, 'reserve_' + status, borrower, detail)
    record(db, year, 'credit_' + status, lender, detail)


def payment(db, event):
    """Payment.

    Parameters: db, event.
    """
    year = event.due_tick // scheduler.DAYS_PER_YEAR
    identity = event.subject_id
    row = db.execute("""
        SELECT o.provider,o.beneficiary,o.principal-o.repaid,o.expires,
            p.death,q.death,p.home,q.home,q.loyalty,q.ambition
        FROM spiritual_obligations o JOIN people p ON p.id=o.provider
        JOIN people q ON q.id=o.beneficiary
        WHERE o.id=? AND o.wake=? AND o.status='open'
    """, (identity, event.id)).fetchone()
    if not row:
        return
    lender, borrower, balance, expires, lost, dead, home, residence, loyalty, ambition = row
    if lost is not None or dead is not None:
        close(db, identity, year, 'released', 'death of a party', dispatched=True)
        return
    trust, affection, resentment, _, _ = edge_for(db, borrower, lender)
    willing = loyalty + trust + affection >= ambition + resentment
    room = sum(capacity for _, capacity in space(db, lender))
    amount = transfer(db, identity, year, borrower, lender, balance, 3) if willing else 0
    balance -= amount
    db.execute('UPDATE spiritual_obligations SET repaid=repaid+? WHERE id=?', (amount, identity))
    if not balance:
        result = 'paid in full'
    elif home != residence:
        result = 'separated'
    elif not willing:
        result = 'refusal'
    elif not room:
        result = 'provider at capacity'
    elif amount:
        result = 'partial payment'
    else:
        result = 'unable to transfer'
    db.execute("""
        INSERT INTO repayment_history(obligation,year,amount,outstanding,result)
        VALUES(?,?,?,?,?)
    """, (identity, year, amount, balance, result))
    if not balance:
        close(db, identity, year, 'repaid', result, dispatched=True)
    elif year < expires:
        schedule_payment(db, identity, year, year + 1)
    else:
        _, regard_for_borrower, anger, _, _ = edge_for(db, lender, borrower)
        if not room:
            status = 'released'
        elif willing and regard_for_borrower - anger >= 60:
            status = 'forgiven'
        else:
            status = 'default'
        close(db, identity, year, status, result, dispatched=True)


def reconcile(db, year):
    """Reconcile.

    Parameters: db, year.
    """
    for identity, lost, dead, state in db.execute("""SELECT
        o.id,
        p.death,
        q.death,
        e.state
    FROM spiritual_obligations o
        JOIN people p ON p.id=o.provider JOIN people q ON q.id=o.beneficiary
        LEFT JOIN scheduled_events e ON e.id=o.wake
        WHERE o.status='open' AND (p.death IS NOT NULL OR q.death IS NOT NULL
            OR e.state IS NULL OR e.state<>'pending') ORDER BY o.id
    """).fetchall():
        note = 'death of a party' if lost is not None or dead is not None else 'payment event unavailable'
        close(db, identity, year, 'released', note, dispatched=state == 'failed')


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        id,
        provider,
        beneficiary,
        granted,
        due,
        principal,
        repaid,
        status,
        settled,
        reason
    FROM spiritual_obligations WHERE provider=? OR beneficiary=?
        ORDER BY granted DESC,id DESC LIMIT 15 OFFSET ?
    """, (person, person, (page - 1) * 15)).fetchall()
    if not rows:
        print('No spiritual obligations on this page.')
    for identity, lender, borrower, start, due, total, paid, status, end, reason in rows:
        print(f'#{identity} | {start} | #{lender} to #{borrower} | {total} qi | {status}')
        if status != 'gift':
            print(f'  Repaid {paid} | due {due}' + (f' | closed {end}' if end is not None else ''))
        print(f'  {reason}')
        for year, giver, outlet, receiver, inlet, amount in db.execute("""SELECT
            year,
            giver,
            outlet,
            recipient,
            inlet,
            amount
        FROM reserve_transfers
            WHERE obligation=? ORDER BY id
        """, (identity,)):
            print(f'  {year} | #{giver} {outlet} to #{receiver} {inlet} | {amount} qi')
        for year, amount, outstanding, result in db.execute("""SELECT
            year,
            amount,
            outstanding,
            result
        FROM repayment_history
            WHERE obligation=? ORDER BY id
        """, (identity,)):
            print(f'  {year} {result} | paid {amount} | remaining {outstanding}')
