"""Dated breakthrough commitments, consumed preparation and observed gates."""

from mandate_sim.cultivation import foundations
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import fields, provenance, rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE breakthrough_plans(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    person INTEGER NOT NULL REFERENCES people(id),
    target INTEGER NOT NULL CHECK(target BETWEEN 3 AND 10),
    design TEXT NOT NULL, revision INTEGER NOT NULL, built INTEGER NOT NULL,
    prior_integrity INTEGER NOT NULL, prior_capacity INTEGER NOT NULL, prior_control INTEGER NOT NULL,
    initial_progress INTEGER NOT NULL, required_progress INTEGER NOT NULL,
    route TEXT NOT NULL CHECK(route IN ('channel','patient')),
    qi INTEGER NOT NULL CHECK(qi>=0), intended TEXT NOT NULL,
    prior_years INTEGER NOT NULL CHECK(prior_years>=0), minimum_days INTEGER NOT NULL CHECK(minimum_days>0),
    opening INTEGER NOT NULL REFERENCES events(id), attempt INTEGER UNIQUE REFERENCES breakthrough_attempts(id),
    decision INTEGER REFERENCES events(id), closed INTEGER, outcome TEXT,
    CHECK((closed IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX active_breakthrough_plan ON breakthrough_plans(person) WHERE closed IS NULL;
CREATE INDEX breakthrough_plan_history ON breakthrough_plans(person,work DESC);
CREATE TABLE advancement_barriers(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    target INTEGER NOT NULL, reason TEXT NOT NULL, progress INTEGER NOT NULL, required INTEGER NOT NULL,
    diagnosis TEXT NOT NULL, remedy TEXT NOT NULL, work INTEGER REFERENCES work_orders(id),
    UNIQUE(person,year,target,reason)
);
CREATE INDEX advancement_barrier_history ON advancement_barriers(person,year DESC,id DESC);
"""


def barrier(db, person, year, target, reason, progress, needed, work=None):
    # Diagnosis is limited to the practitioner's own experience.
    """Barrier.

    Parameters: db, person, year, target, reason, progress, needed, work.
    """
    clues = {
        'requires reconstruction': ('structure at its limit', 'rebuild the foundation'),
        'bound support unavailable': ('lost contact with support', 'restore the bond or reconstruct'),
        'unfinished consolidation': ('structure still settling', 'attune'),
        'upkeep overdue': ('maintenance in arrears', 'mend'),
        'inner practice in progress': ('already committed', 'finish current practice'),
        'insufficient progress': ('insufficient accumulated practice', 'continue training'),
        'food shortage': ('local provisions unavailable', 'wait for food'),
        'practice unavailable': ('unable to reserve practice', 'finish existing commitments'),
        'path sealed': ('access suspended', 'recover before unsealing'),
        'unsettled spiritual field': ('disturbed local resonance', 'wait for the site to recover'),
    }
    diagnosis, remedy = clues.get(reason, ('preparation disrupted', 'reassess after recovery'))
    previous = db.execute("""SELECT
        target,
        reason,
        work
    FROM advancement_barriers WHERE person=?
        ORDER BY year DESC,id DESC LIMIT 1""", (person,)).fetchone()
    if previous == (target, reason, work):
        return
    db.execute("""INSERT OR IGNORE INTO advancement_barriers
        (person,year,target,reason,progress,required,diagnosis,remedy,work)
        VALUES(?,?,?,?,?,?,?,?,?)""", (person, year, target, reason, progress, needed, diagnosis, remedy, work))


def plan(db, year, candidate):
    """Plan.

    Parameters: db, year, candidate.
    """
    person, realm = candidate[:2]
    if db.execute('SELECT 1 FROM breakthrough_plans WHERE person=? AND closed IS NULL',
                  (person,)).fetchone():
        return
    row = db.execute("""SELECT p.home,p.progress,p.birth+p.lifespan-?,p.ambition,f.design,
        f.revision,f.built,f.integrity,f.capacity,f.control,c.prepared,
        coalesce((SELECT sum(reserve) FROM qi_channels q WHERE q.person=p.id AND q.injury<15),0)
        FROM people p JOIN foundation_structures f ON f.person=p.id
        JOIN cultivation_foundations c ON c.person=p.id WHERE p.id=? AND f.realm=p.realm""",
                     (year, person)).fetchone()
    if not row:
        return
    site, progress, left, ambition, design, revision, built, integrity, capacity, control, prepared, stock = row
    gate = foundations.gate(db, person, realm)
    reason = gate.reason or tasks.obstacle(db, person, site)
    if db.execute("""SELECT 1 FROM field_sources WHERE site=? AND
            (condition<30 OR pollution>=55)""", (site,)).fetchone():
        reason = reason or 'unsettled spiritual field'
    if progress < gate.progress:
        reason = reason or 'insufficient progress'
    if reason:
        barrier(db, person, year, realm + 1, reason, progress, gate.progress)
        return
    cost = 2 * realm + gate.load // 4
    use_channel = stock >= cost
    # Without opened channels a slower breathing method exchanges time for qi.
    route = 'channel' if use_channel else 'patient'
    reserve = cost if use_channel else 0
    aim = 'refined' if ambition >= 70 and left > gate.preparation + 12 and integrity >= 65 else 'ordinary'
    years = gate.preparation + int(not use_channel) + int(aim == 'refined')
    credit = 0 if prepared is None else max(0, min(years - 1, year - prepared))
    duration = (years - credit) * scheduler.DAYS_PER_YEAR
    work = tasks.start(db, actor=person, site=site, activity='attempt breakthrough', slot='inner practice',
                       now=scheduler.year_tick(year), duration=duration, qi=reserve,
                       context={'target': realm + 1, 'design': design, 'revision': revision},
                       motive=f'{aim} realm {realm+1} through {route} preparation')
    if not work:
        barrier(db, person, year, realm + 1, 'practice unavailable', progress, gate.progress)
        return
    db.execute('UPDATE cultivation_foundations SET prepared=? WHERE person=?', (year - credit, person))
    fields.bind(db, work, site, 30, 54)
    opening = record(db, year, 'tribulation_prepared', person,
                     f'Work #{work} toward realm {realm+1} using {route} preparation, {reserve} qi held')
    db.execute("""INSERT INTO breakthrough_plans(work,person,target,design,revision,built,
        prior_integrity,prior_capacity,prior_control,initial_progress,required_progress,
        route,qi,intended,prior_years,minimum_days,opening)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
               (work, person, realm + 1, design, revision, built, integrity, capacity, control, progress,
                gate.progress, route, reserve, aim, credit, duration, opening))


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    from mandate_sim.cultivation import tribulations

    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT b.target,b.design,b.revision,b.built,b.minimum_days,b.qi,
        p.realm,p.progress,f.design,f.revision,f.built,c.prepared,b.required_progress,
        coalesce((SELECT sum(e.quantity) FROM channel_escrow e JOIN qi_channels q
            ON q.person=e.person AND q.channel=e.channel WHERE e.work=b.work
            AND e.released IS NULL AND e.person=b.person AND q.injury<15),0)
        FROM breakthrough_plans b JOIN people p ON p.id=b.person
        JOIN foundation_structures f ON f.person=p.id JOIN cultivation_foundations c ON c.person=p.id
        WHERE b.work=? AND b.person=? AND b.closed IS NULL""", (order.id, order.actor)).fetchone()
    if not row:
        return tasks.Outcome('missing breakthrough plan', 'interrupted', 0)
    target, design, revision, built, days, qi, realm, progress, current, rev, created, prepared, needed, held = row
    gate = foundations.gate(db, order.actor, realm, work=order.id)
    reason = gate.reason
    if ((realm + 1, current, rev, created) != (target, design, revision, built) or
            order.context != {'target': target, 'design': design, 'revision': revision}):
        reason = 'structure changed'
    elif prepared is None or order.due - order.started < days or year - prepared < gate.preparation:
        reason = 'preparation incomplete'
    elif progress < max(needed, gate.progress):
        reason = 'insufficient progress'
    elif held < qi:
        reason = 'reserved channel damaged'
    elif not fields.suitable(db, order.id):
        reason = 'unsettled spiritual field'
    candidates = tribulations.candidates(db, year, order.actor)
    if not candidates:
        reason = reason or 'candidate no longer eligible'
    if reason:
        barrier(db, order.actor, year, target, reason,
                progress, max(needed, gate.progress), order.id)
        return tasks.Outcome(reason, 'interrupted', 25)
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    success = tribulations.attempt(db, year, seed, rules.get(db, 'realm-lifespan'), candidates[0],
                                   order=order, gate=gate)
    if success:
        return tasks.Outcome(f'advanced to realm {target}')
    return tasks.Outcome(f'realm {target} setback', 'failed')


def record_result(db, order, attempt, event):
    """Record result.

    Parameters: db, order, attempt, event.
    """
    opening = db.execute('SELECT opening FROM breakthrough_plans WHERE work=?',
                         (order.id,)).fetchone()[0]
    provenance.link(db, event, opening, 'breakthrough preparation')
    db.execute('UPDATE breakthrough_plans SET decision=?,attempt=? WHERE work=?',
               (event, attempt, order.id))


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    row = db.execute("""SELECT
        opening,
        decision
    FROM breakthrough_plans
        WHERE work=? AND closed IS NULL""", (order.id,)).fetchone()
    if not row:
        return
    opening, event = row
    if event is None:
        reason = db.execute('SELECT result FROM work_orders WHERE id=?', (order.id,)).fetchone()[0]
        event = provenance.record_after(db, tick // scheduler.DAYS_PER_YEAR, 'tribulation_interrupted',
                                        order.actor, f'Work #{order.id} ended during preparation, {reason}', ((opening, 'preparation'),))
    db.execute('UPDATE breakthrough_plans SET decision=?,closed=?,outcome=? WHERE work=?',
               (event, tick, status, order.id))
    db.execute('UPDATE cultivation_foundations SET prepared=NULL WHERE person=?', (order.actor,))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for row in page_rows(db, """SELECT b.work,w.site,b.target,b.design,b.revision,b.prior_integrity,
        b.prior_capacity,b.prior_control,b.initial_progress,b.required_progress,b.route,b.qi,b.intended,
        b.prior_years,w.started,w.due,w.status,b.attempt,b.opening,b.decision,w.result
        FROM breakthrough_plans b JOIN work_orders w ON w.id=b.work WHERE b.person=?
        ORDER BY w.started DESC,b.work DESC""", (person,), page):
        (work, site, target, design, version, integrity, capacity, control, progress, needed, route, qi,
         intended, credit, started, due, state, attempt, opening, decision, result) = row
        print(
            f'Work #{work} | site #{site} | realm {target} | {intended} | ticks {started}-{due} | {state}')
        print(f'  {design} v{version} | integrity {integrity} | capacity {capacity} | control {control}')
        print(f'  {route} | progress {progress}/{needed} | {qi} qi held at start | {credit} earlier years')
        print(
            f'  Events #{opening} -> {decision or "-"} | trial {attempt or "-"} | {result or "preparing"}')


def inspect_barriers(db, person, page=1):
    """Inspect barriers.

    Parameters: db, person, page.
    """
    for year, target, reason, progress, needed, diagnosis, remedy, work in page_rows(db, """
        SELECT year,target,reason,progress,required,diagnosis,remedy,work FROM advancement_barriers
        WHERE person=? ORDER BY year DESC,id DESC""", (person,), page):
        print(f'{year} | realm {target} | actual {reason} | {progress}/{needed} | work {work or "-"}')
        print(f'  Personal assessment | {diagnosis} | {remedy}')
