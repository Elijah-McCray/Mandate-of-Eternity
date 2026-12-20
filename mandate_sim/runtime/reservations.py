"""Shared time-slot reservations across work, practice, travel and research."""

from mandate_sim.runtime import scheduler


SCHEMA = """
CREATE TABLE practice_reservations(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    slot TEXT NOT NULL,
    owner_type TEXT NOT NULL CHECK(owner_type IN ('work','regimen','seclusion','expedition','journey','research')),
    owner_id INTEGER NOT NULL,
    activity TEXT NOT NULL,
    started INTEGER NOT NULL,
    due INTEGER NOT NULL CHECK(due>started),
    released INTEGER,
    release_reason TEXT,
    CHECK((released IS NULL)=(release_reason IS NULL))
);
CREATE UNIQUE INDEX one_current_reservation ON practice_reservations(person,slot)
    WHERE released IS NULL;
CREATE INDEX reservation_history ON practice_reservations(person,started DESC,id DESC);
CREATE INDEX reservation_due ON practice_reservations(due,id) WHERE released IS NULL;
"""

REVISION_SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_reservation_changes(
    id INTEGER PRIMARY KEY,
    reservation INTEGER NOT NULL REFERENCES practice_reservations(id),
    tick INTEGER NOT NULL,
    prior_due INTEGER NOT NULL,
    due INTEGER NOT NULL CHECK(due>tick),
    reason TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reservation_change_history ON practice_reservation_changes(reservation,tick,id);
"""


def upgrade_owner_types(db):
    """Upgrade owner types.

    Parameters: db.
    """
    row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='practice_reservations'").fetchone()
    if not row or "'research'" in row[0]:
        return
    history_exists = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='practice_reservation_changes'").fetchone()
    history = db.execute('SELECT id,reservation,tick,prior_due,due,reason FROM practice_reservation_changes ORDER BY id').fetchall(
    ) if history_exists else []
    if history_exists:
        db.execute('DROP TABLE practice_reservation_changes')
    db.execute('''CREATE TABLE practice_reservations_rebuild(
        id INTEGER PRIMARY KEY,
        person INTEGER NOT NULL REFERENCES people(id),
        slot TEXT NOT NULL,
        owner_type TEXT NOT NULL CHECK(owner_type IN ('work','regimen','seclusion','expedition','journey','research')),
        owner_id INTEGER NOT NULL,
        activity TEXT NOT NULL,
        started INTEGER NOT NULL,
        due INTEGER NOT NULL CHECK(due>started),
        released INTEGER,
        release_reason TEXT,
        CHECK((released IS NULL)=(release_reason IS NULL))
    )''')
    db.execute('''INSERT INTO practice_reservations_rebuild
        SELECT id,person,slot,owner_type,owner_id,activity,started,due,released,release_reason
        FROM practice_reservations''')
    db.execute('DROP TABLE practice_reservations')
    db.execute('ALTER TABLE practice_reservations_rebuild RENAME TO practice_reservations')
    db.execute('''CREATE UNIQUE INDEX one_current_reservation ON practice_reservations(person,slot)
        WHERE released IS NULL''')
    db.execute('CREATE INDEX reservation_history ON practice_reservations(person,started DESC,id DESC)')
    db.execute('CREATE INDEX reservation_due ON practice_reservations(due,id) WHERE released IS NULL')
    for statement in REVISION_SCHEMA.split(';'):
        if statement.strip():
            db.execute(statement)
    if history:
        db.executemany('''INSERT INTO practice_reservation_changes
            (id,reservation,tick,prior_due,due,reason) VALUES(?,?,?,?,?,?)''', history)


def available(db, person, slot, owner_type=None, owner_id=None):
    """Available.

    Parameters: db, person, slot, owner_type, owner_id.
    """
    if owner_type == 'seclusion':
        if db.execute("""SELECT 1 FROM practice_reservations WHERE person=? AND released IS NULL
                AND NOT(owner_type='seclusion' AND owner_id=?)""", (person, owner_id)).fetchone():
            return False
    elif db.execute('SELECT 1 FROM secluded_studies WHERE person=? AND ended IS NULL',
                    (person,)).fetchone():
        return False
    active = db.execute('''SELECT
        owner_type,
        owner_id
    FROM practice_reservations
        WHERE person=? AND slot=? AND released IS NULL''', (person, slot)).fetchone()
    if active and active != (owner_type, owner_id):
        return False
    research = db.execute('''SELECT owner_id FROM practice_reservations
        WHERE person=? AND owner_type='research' AND released IS NULL ORDER BY id LIMIT 1''',
                          (person,)).fetchone()
    if research and not (owner_type == 'research' and research[0] == owner_id):
        return False
    if owner_type == 'research':
        other = db.execute('''SELECT 1 FROM practice_reservations
            WHERE person=? AND released IS NULL AND NOT(owner_type='research' AND owner_id=?) LIMIT 1''',
                           (person, owner_id)).fetchone()
        if other:
            return False
        work = db.execute("SELECT id FROM work_orders WHERE actor=? AND status='active' LIMIT 1",
                          (person,)).fetchone()
        if work:
            return False
    expedition = db.execute('''SELECT e.id FROM expedition_members m JOIN expeditions e ON e.id=m.expedition
        WHERE m.person=? AND m.released IS NULL AND e.ended IS NULL ORDER BY e.id LIMIT 1''',
                            (person,)).fetchone()
    if expedition and not (owner_type == 'expedition' and expedition[0] == owner_id):
        return False
    journey = db.execute('SELECT id FROM study_journeys WHERE person=? AND ended IS NULL ORDER BY id LIMIT 1',
                         (person,)).fetchone()
    if journey and not (owner_type == 'journey' and journey[0] == owner_id):
        return False
    if owner_type in ('expedition', 'journey'):
        other = db.execute('''SELECT 1 FROM practice_reservations
            WHERE person=? AND released IS NULL AND NOT(owner_type=? AND owner_id=?) LIMIT 1''',
                           (person, owner_type, owner_id)).fetchone()
        if other:
            return False
    work = db.execute('''SELECT id FROM work_orders WHERE actor=? AND slot=? AND status='active'
        ORDER BY id''', (person, slot)).fetchall()
    if any(not (owner_type == 'work' and row[0] == owner_id) for row in work):
        return False
    if slot == 'inner practice':
        regimens = db.execute('SELECT id FROM cultivation_regimens WHERE person=? AND ended IS NULL',
                              (person,)).fetchall()
        if any(not (owner_type == 'regimen' and row[0] == owner_id) for row in regimens):
            return False
        studies = db.execute('SELECT id FROM secluded_studies WHERE person=? AND ended IS NULL',
                             (person,)).fetchall()
        if any(not (owner_type == 'seclusion' and row[0] == owner_id) for row in studies):
            return False
    return True


def acquire(db, person, slot, owner_type, owner_id, activity, started, due):
    """Acquire.

    Parameters: db, person, slot, owner_type, owner_id, activity, started, due.
    """
    if owner_type not in ('work', 'regimen', 'seclusion', 'expedition', 'journey', 'research') or due <= started:
        raise ValueError('Invalid reservation owner or interval')
    if not available(db, person, slot, owner_type, owner_id):
        return False
    return bool(db.execute('''INSERT OR IGNORE INTO practice_reservations
        (person,slot,owner_type,owner_id,activity,started,due)
        VALUES(?,?,?,?,?,?,?)''',
                           (person, slot, owner_type, owner_id, activity, started, due)).rowcount)


def release(db, person, slot, owner_type, owner_id, tick, reason):
    """Release.

    Parameters: db, person, slot, owner_type, owner_id, tick, reason.
    """
    return bool(db.execute('''UPDATE practice_reservations SET released=?,release_reason=?
        WHERE person=? AND slot=? AND owner_type=? AND owner_id=? AND released IS NULL''',
                           (tick, reason, person, slot, owner_type, owner_id)).rowcount)


def revise(db, person, slot, owner_type, owner_id, tick, due, reason):
    """Revise.

    Parameters: db, person, slot, owner_type, owner_id, tick, due, reason.
    """
    row = db.execute('''SELECT
        id,
        due,started
    FROM practice_reservations
        WHERE person=? AND slot=? AND owner_type=? AND owner_id=? AND released IS NULL''',
                     (person, slot, owner_type, owner_id)).fetchone()
    if not row:
        return False
    identity, prior_due, started = row
    if due <= tick:
        raise ValueError('Reservation deadline must follow its revision tick')
    previous = db.execute('SELECT tick FROM practice_reservation_changes WHERE reservation=? ORDER BY id DESC LIMIT 1',(identity,)).fetchone()
    if tick < started or (previous and tick<previous[0]):
        raise ValueError('Reservation deadline revisions cannot be backdated')
    if due == prior_due:
        return True
    db.execute('UPDATE practice_reservations SET due=? WHERE id=?', (due, identity))
    db.execute('''INSERT INTO practice_reservation_changes
        (reservation,tick,prior_due,due,reason) VALUES(?,?,?,?,?)''',
               (identity, tick, prior_due, due, reason))
    return True


def install(db):
    """Backfill reservations for non-overlapping activities in existing saves."""
    for owner, person, slot, activity, started, due in db.execute('''SELECT
        id,
        actor,
        slot,
        activity,
        started,
        due
    FROM work_orders WHERE status='active' ORDER BY actor,slot,started,id''').fetchall():
        acquire(db, person, slot, 'work', owner, activity, started, due)
    for owner, person, activity, started, due in db.execute('''SELECT
        id,
        person,
        approach,
        opened,
        due
    FROM cultivation_regimens WHERE ended IS NULL ORDER BY person,opened,id''').fetchall():
        acquire(db, person, 'inner practice', 'regimen', owner, activity,
                scheduler.year_tick(started), scheduler.year_tick(due))
    for owner, person, activity, started, due in db.execute('''SELECT
        id,
        person,
        way,
        began,
        finish
    FROM secluded_studies WHERE ended IS NULL ORDER BY person,began,id''').fetchall():
        acquire(db, person, 'inner practice', 'seclusion', owner, activity,
                scheduler.year_tick(started), scheduler.year_tick(due))
    for owner, person, started in db.execute('''SELECT
        e.id,
        m.person,
        e.started
    FROM expeditions e JOIN expedition_members m ON m.expedition=e.id
        WHERE e.ended IS NULL AND m.released IS NULL ORDER BY m.person,e.started,e.id''').fetchall():
        acquire(db, person, 'expedition travel', 'expedition', owner, f'expedition #{owner}',
                scheduler.year_tick(started), scheduler.year_tick(started + 3))
    for owner, person, started, due in db.execute('''SELECT
        id,
        person,
        began,
        due
    FROM study_journeys
        WHERE ended IS NULL ORDER BY person,began,id''').fetchall():
        acquire(db, person, 'journey travel', 'journey', owner, f'study journey #{owner}',
                scheduler.year_tick(started), scheduler.year_tick(max(started + 1, due)))
    for project, mentor, apprentice, started in db.execute('''SELECT
        project,
        mentor,
        apprentice,
        started
    FROM research_partnerships WHERE ended IS NULL ORDER BY project''').fetchall():
        due = scheduler.year_tick(started + 1)
        for person in (mentor, apprentice):
            acquire(db, person, 'research', 'research', project, f'research project #{project}',
                    scheduler.year_tick(started), due)


def reconcile(db, tick):
    """Reconcile.

    Parameters: db, tick.
    """
    rows = db.execute('''SELECT
        id,
        person,
        slot,
        owner_type,
        owner_id
    FROM practice_reservations
        WHERE released IS NULL ORDER BY id''').fetchall()
    for identity, person, slot, kind, owner in rows:
        if kind == 'work':
            alive = db.execute(
                "SELECT 1 FROM work_orders WHERE id=? AND status='active'", (owner,)).fetchone()
        elif kind == 'regimen':
            alive = db.execute(
                'SELECT 1 FROM cultivation_regimens WHERE id=? AND ended IS NULL', (owner,)).fetchone()
        elif kind == 'seclusion':
            alive = db.execute(
                'SELECT 1 FROM secluded_studies WHERE id=? AND ended IS NULL', (owner,)).fetchone()
        elif kind == 'expedition':
            alive = db.execute(
                'SELECT 1 FROM expeditions WHERE id=? AND ended IS NULL', (owner,)).fetchone()
        elif kind == 'journey':
            alive = db.execute(
                'SELECT 1 FROM study_journeys WHERE id=? AND ended IS NULL', (owner,)).fetchone()
        else:
            alive = db.execute(
                'SELECT 1 FROM research_partnerships WHERE project=? AND ended IS NULL', (owner,)).fetchone()
        if not alive:
            db.execute('''UPDATE practice_reservations SET released=?,release_reason='owner closed'
                WHERE id=? AND released IS NULL''', (tick, identity))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if page < 1 or page > 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT
        id,
        slot,
        owner_type,
        owner_id,
        activity,
        started,
        due,
        released,
        release_reason
    FROM practice_reservations WHERE person=? ORDER BY started DESC,id DESC LIMIT 21 OFFSET ?''',
                      (person, (page - 1) * 20)).fetchall()
    if not rows:
        print('No reservations on this page.')
    for identity, slot, kind, owner, activity, started, due, released, reason in rows[:20]:
        state = 'active' if released is None else f'released {released} ({reason})'
        print(f'#{identity} {slot} | {activity} ({kind} #{owner}) | ticks {started}-{due} | {state}')
        for tick, old_due, new_due, why in db.execute('''SELECT
            tick,
            prior_due,
            due,
            reason
        FROM practice_reservation_changes WHERE reservation=? ORDER BY tick,id''', (identity,)):
            print(f'  Revised at {tick}: due {old_due} -> {new_due} ({why})')
    if len(rows) > 20:
        print(f'More results on page {page+1}.')


def inspect_all(db, page=1):
    """Inspect all.

    Parameters: db, page.
    """
    if page < 1 or page > 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT
        r.id,
        r.person,
        p.name,
        r.slot,
        r.owner_type,
        r.owner_id,
        r.activity,
        r.started,
        r.due
    FROM practice_reservations r JOIN people p ON p.id=r.person
        WHERE r.released IS NULL ORDER BY r.due,r.person,r.id LIMIT 31 OFFSET ?''',
                      ((page - 1) * 30,)).fetchall()
    if not rows:
        print('No active reservations on this page.')
    for identity, person, name, slot, kind, owner, activity, started, due in rows[:30]:
        print(f'#{identity} {name} (person #{person}) | {slot}: {activity} ({kind} #{owner}) '
              f'| ticks {started}-{due}')
    if len(rows) > 30:
        print(f'More active reservations on page {page+1}.')
