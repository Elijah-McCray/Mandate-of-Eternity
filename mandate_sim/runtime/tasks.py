"""Versioned work orders. The simulation owns the outer transaction."""

from dataclasses import dataclass
import json

from mandate_sim.runtime import scheduler
from mandate_sim.runtime import reservations
from mandate_sim.runtime import work_contracts
from mandate_sim.world.civilization import record
from mandate_sim.cultivation import energy


SCHEMA = """
CREATE TABLE work_orders(
    id INTEGER PRIMARY KEY,
    actor INTEGER NOT NULL REFERENCES people(id),
    site INTEGER NOT NULL REFERENCES settlements(id),
    activity TEXT NOT NULL,
    slot TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1 CHECK(version>0),
    started INTEGER NOT NULL,
    due INTEGER NOT NULL CHECK(due>started),
    wake INTEGER UNIQUE REFERENCES scheduled_events(id),
    context TEXT NOT NULL,
    motive TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK(status IN ('active','completed','interrupted','failed')),
    closed INTEGER,
    result TEXT,
    CHECK((closed IS NULL)=(status='active'))
);
CREATE UNIQUE INDEX occupied_work_slot ON work_orders(actor,slot) WHERE status='active';
CREATE INDEX work_history ON work_orders(actor,started DESC,id DESC);
CREATE INDEX work_by_site ON work_orders(site,slot,due) WHERE status='active';
CREATE TABLE channel_escrow(
    work INTEGER NOT NULL REFERENCES work_orders(id),
    person INTEGER NOT NULL,
    channel TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity>0),
    spent INTEGER NOT NULL DEFAULT 0 CHECK(spent>=0),
    returned INTEGER NOT NULL DEFAULT 0 CHECK(returned>=0),
    dissipated INTEGER NOT NULL DEFAULT 0 CHECK(dissipated>=0),
    released INTEGER,
    PRIMARY KEY(work,person,channel),
    FOREIGN KEY(person,channel) REFERENCES qi_channels(person,channel),
    CHECK(spent+returned+dissipated<=quantity),
    CHECK(released IS NULL OR spent+returned+dissipated=quantity)
);
CREATE INDEX open_escrow ON channel_escrow(person,channel) WHERE released IS NULL;
CREATE TABLE work_transitions(
    work INTEGER NOT NULL REFERENCES work_orders(id),
    version INTEGER NOT NULL,
    tick INTEGER NOT NULL,
    state TEXT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY(work,version)
);
"""


@dataclass(frozen=True)
class Order:
    """Order data and behavior."""
    id: int
    actor: int
    site: int
    activity: str
    slot: str
    version: int
    started: int
    due: int
    wake: int
    context: dict


@dataclass(frozen=True)
class Outcome:
    """Outcome data and behavior."""
    reason: str
    status: str = 'completed'
    spend_percent: int = 100


class Unavailable(Exception):
    """Expected contention or a prerequisite that changed before acceptance."""


def lookup(db, work):
    """Lookup.

    Parameters: db, work.
    """
    row = db.execute("""SELECT
        id,
        actor,
        site,
        activity,
        slot,
        version,
        started,
        due,
        wake,
        context
    FROM work_orders WHERE id=? AND status='active'
    """, (work,)).fetchone()
    if row:
        return Order(*row[:-1], json.loads(row[-1]))


def obstacle(db, actor, site):
    """Obstacle.

    Parameters: db, actor, site.
    """
    row = db.execute("""
        SELECT death,home,
            EXISTS(SELECT 1 FROM away_residents WHERE person=p.id),
            EXISTS(SELECT 1 FROM illness_episodes WHERE person=p.id AND resolved IS NULL),
            EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL),
            s.shortage
        FROM people p JOIN settlements s ON s.id=p.home WHERE p.id=?
    """, (actor,)).fetchone()
    if not row or row[0] is not None:
        return 'death'
    if row[1] != site:
        return 'relocation'
    for active, reason in zip(row[2:], ('travel', 'illness', 'seclusion', 'food shortage')):
        if active:
            return reason


def reserve(db, work, person, amount):
    """Reserve.

    Parameters: db, work, person, amount.
    """
    if amount < 0:
        raise ValueError('Negative reserve request')
    if not amount:
        return
    channels = db.execute("""SELECT
        channel,
        reserve
    FROM qi_channels
        WHERE person=? AND injury<15 AND reserve>0
        ORDER BY reserve DESC,channel
    """, (person,)).fetchall()
    for channel, stock in channels:
        take = min(amount, stock)
        if not energy.withdraw(db, person, channel, take, healthy=True):
            raise Unavailable('Channel changed')
        db.execute("""
            INSERT INTO channel_escrow(work,person,channel,quantity) VALUES(?,?,?,?)
        """, (work, person, channel, take))
        amount -= take
        if not amount:
            return
    raise Unavailable('Insufficient healthy qi reserves')


def settle(db, work, tick, percent, *, person=None):
    """Settle.

    Parameters: db, work, tick, percent, person.
    """
    if not 0 <= percent <= 100:
        raise ValueError('Invalid settlement percentage')
    rows = db.execute("""SELECT
        e.person,
        e.channel,
        e.quantity,
        q.reserve,
        q.depth,
        p.realm,
        p.death
    FROM channel_escrow e JOIN qi_channels q USING(person,channel)
        JOIN people p ON p.id=e.person
        WHERE e.work=? AND e.released IS NULL AND (? IS NULL OR e.person=?)
        ORDER BY e.person,e.channel
    """, (work, person, person)).fetchall()
    for person, channel, total, stock, depth, realm, death in rows:
        spent = (total * percent + 99) // 100
        room = max(0, energy.limit(db, person, channel, depth, realm) - stock)
        refund = min(total - spent, room) if death is None else 0
        if refund:
            if not energy.deposit(db, person, channel, refund):
                raise Unavailable('Channel capacity changed')
        db.execute("""
            UPDATE channel_escrow SET spent=?,returned=?,dissipated=?,released=?
            WHERE work=? AND person=? AND channel=? AND released IS NULL
        """, (spent, refund, total - spent - refund, tick, work, person, channel))


def enqueue(db, work, version, now, due):
    """Enqueue.

    Parameters: db, work, version, now, due.
    """
    return scheduler.schedule(
        db, kind='work_due', subject_type='work', subject_id=work,
        payload={'version': version}, dedupe_key=f'work:{work}:{version}',
        phase=40, created_tick=now, due_tick=due,
    )


def start(db, *, actor, site, activity, slot, now, duration, context,
          motive, qi=0, capacity=None):
    """Start.

    Parameters: db, actor, site, activity, slot, now, duration, context, motive, qi, capacity.
    """
    work_contracts.validate(activity, slot, context)
    if not db.in_transaction:
        raise RuntimeError('Work orders require a world transaction')
    if duration <= 0 or now < 0 or duration > (1 << 63) - 1 - now:
        raise ValueError('Work interval outside the simulation clock')
    if obstacle(db, actor, site):
        return None
    if slot == 'inner practice' and activity not in ('unseal path', 'mend', 'reconstruct',
                                                     'rebind support', 'reflection', 'renew anchor', 'purify', 'attune'):
        from mandate_sim.cultivation import capability

        if capability.sealed(db, actor):
            return None
    if db.execute("""
        SELECT 1 FROM work_orders WHERE actor=? AND slot=? AND status='active'
    """, (actor, slot)).fetchone():
        return None
    if capacity is not None:
        occupied = db.execute("""
            SELECT count(*) FROM work_orders WHERE site=? AND slot=? AND status='active'
        """, (site, slot)).fetchone()[0]
        if occupied >= capacity:
            return None
    data = json.dumps(context, sort_keys=True, allow_nan=False)
    db.execute('SAVEPOINT accept_work')
    try:
        work = db.execute("""
            INSERT INTO work_orders(actor,site,activity,slot,started,due,context,motive)
            VALUES(?,?,?,?,?,?,?,?)
        """, (actor, site, activity, slot, now, now + duration, data, motive)).lastrowid
        if not reservations.acquire(db, actor, slot, 'work', work, activity, now, now + duration):
            raise Unavailable('Practice slot is already reserved')
        reserve(db, work, actor, qi)
        wake = enqueue(db, work, 1, now, now + duration)
        db.execute('UPDATE work_orders SET wake=? WHERE id=?', (wake, work))
        db.execute("""
            INSERT INTO work_transitions VALUES(?,1,?,'active',?)
        """, (work, now, motive))
    except Unavailable:
        db.execute('ROLLBACK TO accept_work')
        return None
    except Exception:
        db.execute('ROLLBACK TO accept_work')
        raise
    finally:
        db.execute('RELEASE accept_work')
    return work


def reschedule(db, order, now, due, reason):
    """Reschedule.

    Parameters: db, order, now, due, reason.
    """
    if not db.in_transaction or now < scheduler.frontier(db):
        raise ValueError('Changing work requires an open transaction at the current clock')
    scheduler.checked_tick(due)
    if not order.started <= now < order.due or due <= now:
        raise ValueError('Cannot revise elapsed work')
    participants = db.execute("""SELECT
        person,
        slot
    FROM practice_reservations
        WHERE owner_type='work' AND owner_id=? AND released IS NULL ORDER BY id""", (order.id,)).fetchall()
    if (order.actor, order.slot) not in participants:
        return False
    changed = db.execute("""
        UPDATE work_orders SET version=version+1,due=?
        WHERE id=? AND version=? AND status='active'
    """, (due, order.id, order.version)).rowcount
    if not changed:
        return False
    for person, slot in participants:
        if not reservations.revise(db, person, slot, 'work', order.id, now, due, reason):
            raise RuntimeError('Participant reservation changed during revision')
    scheduler.cancel(db, order.wake)
    wake = enqueue(db, order.id, order.version + 1, now, due)
    db.execute('UPDATE work_orders SET wake=? WHERE id=?', (wake, order.id))
    db.execute('INSERT INTO work_transitions VALUES(?,?,?,?,?)',
               (order.id, order.version + 1, now, 'revised', reason))
    return True


def finish(db, order, tick, outcome, *, dispatched=False):
    """Finish.

    Parameters: db, order, tick, outcome, dispatched.
    """
    if not db.in_transaction or tick < order.started:
        raise ValueError('Invalid work settlement boundary')
    if outcome.status not in ('completed', 'interrupted', 'failed'):
        raise ValueError('Invalid work outcome')
    changed = db.execute("""
        UPDATE work_orders SET status=?,closed=?,result=?,version=version+1
        WHERE id=? AND version=? AND status='active'
    """, (outcome.status, tick, outcome.reason, order.id, order.version)).rowcount
    if not changed:
        return False
    if not dispatched:
        scheduler.cancel(db, order.wake)
    reservations.release(db, order.actor, order.slot, 'work', order.id, tick, outcome.reason)
    settle(db, order.id, tick, outcome.spend_percent)
    from mandate_sim.runtime import work_settlement
    work_settlement.close(db, order, tick, outcome.status)
    db.execute("""UPDATE practice_reservations SET released=?,release_reason=?
        WHERE owner_type='work' AND owner_id=? AND released IS NULL""",
               (tick, outcome.reason, order.id))
    db.execute('INSERT INTO work_transitions VALUES(?,?,?,?,?)',
               (order.id, order.version + 1, tick, outcome.status, outcome.reason))
    record(db, tick // scheduler.DAYS_PER_YEAR, 'work_' + outcome.status, order.actor,
           f'{order.activity} #{order.id} at settlement #{order.site}: {outcome.reason}')
    return True


def interrupt(db, order, tick, reason, *, dispatched=False):
    """Interrupt.

    Parameters: db, order, tick, reason, dispatched.
    """
    elapsed = max(0, min(tick, order.due) - order.started)
    used = 50 * elapsed // (order.due - order.started)
    return finish(db, order, tick, Outcome(reason, 'interrupted', used),
                  dispatched=dispatched)


def handler(actions):
    """Handler.

    Parameters: actions.
    """
    def resolve(db, event):
        """Resolve.

        Parameters: db, event.
        """
        order = lookup(db, event.subject_id)
        if not order or order.version != event.payload['version'] or order.wake != event.id:
            return
        if event.due_tick != order.due:
            raise ValueError('Mismatched work deadline')
        work_contracts.validate(order.activity, order.slot, order.context)
        reason = obstacle(db, order.actor, order.site)
        if reason:
            interrupt(db, order, order.due, reason, dispatched=True)
            return
        outcome = actions[order.activity](db, order)
        if not finish(db, order, order.due, outcome, dispatched=True):
            raise RuntimeError('Work changed during resolution')
    return resolve


def reconcile(db, tick):
    """Reconcile.

    Parameters: db, tick.
    """
    rows = db.execute("""SELECT
        w.id,
        e.state
    FROM work_orders w JOIN scheduled_events e ON e.id=w.wake
        WHERE w.status='active' ORDER BY w.id
    """).fetchall()
    for work, state in rows:
        order = lookup(db, work)
        reason = obstacle(db, order.actor, order.site)
        if state != 'pending':
            reason = reason or 'wake event ' + state
        if reason or order.due <= tick:
            interrupt(db, order, tick, reason or 'deadline missed', dispatched=state == 'failed')
    reservations.reconcile(db, tick)


def inspect(db, actor, page=1):
    """Inspect.

    Parameters: db, actor, page.
    """
    if page < 1 or page > 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        id,
        activity,
        site,
        started,
        due,
        status,
        motive,
        result,
        closed
    FROM work_orders WHERE actor=? ORDER BY started DESC,id DESC LIMIT 20 OFFSET ?
    """, (actor, (page - 1) * 20)).fetchall()
    if not rows:
        print('No work orders on this page.')
    for work, activity, site, start_tick, due, state, motive, result, end in rows:
        print(f'#{work} {activity} at #{site} | ticks {start_tick} to {due} | {state}')
        print(f'  Motive: {motive}')
        if end is not None:
            print(f'  Closed at {end}: {result}')
        for name, total, spent, returned, lost, released in db.execute("""SELECT
            channel,
            quantity,
            spent,
            returned,
            dissipated,
            released
        FROM channel_escrow WHERE work=? ORDER BY person,channel
        """, (work,)):
            detail = 'reserved' if released is None else f'spent {spent}, returned {returned}, dispersed {lost}'
            print(f'  {name}: {total} qi | {detail}')
