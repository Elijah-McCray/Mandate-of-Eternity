"""Personal responses to witnessed losses, betrayal and dwindling lifespan."""

from mandate_sim.runtime import scheduler, tasks
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE heart_trials(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    theme TEXT NOT NULL,
    started INTEGER NOT NULL,
    trigger_event INTEGER REFERENCES events(id),
    counterpart INTEGER REFERENCES people(id),
    severity INTEGER NOT NULL CHECK(severity BETWEEN 0 AND 100),
    peak INTEGER NOT NULL CHECK(peak BETWEEN severity AND 100),
    last_change INTEGER NOT NULL,
    ended INTEGER,
    resolution TEXT,
    CHECK((ended IS NULL)=(resolution IS NULL))
);
CREATE UNIQUE INDEX unresolved_theme ON heart_trials(person,theme) WHERE ended IS NULL;
CREATE INDEX personal_trials ON heart_trials(person,started DESC,id DESC);
CREATE TABLE heart_changes(
    id INTEGER PRIMARY KEY,
    episode INTEGER NOT NULL REFERENCES heart_trials(id),
    year INTEGER NOT NULL,
    old_value INTEGER NOT NULL,
    new_value INTEGER NOT NULL,
    cause TEXT NOT NULL,
    event INTEGER REFERENCES events(id),
    supporter INTEGER REFERENCES people(id)
);
CREATE INDEX episode_changes ON heart_changes(episode,year,id);
"""


def change(db, episode, year, delta, cause, event=None, supporter=None):
    """Change.

    Parameters: db, episode, year, delta, cause, event, supporter.
    """
    row = db.execute("""SELECT
        person,
        theme,
        severity
    FROM heart_trials WHERE id=? AND ended IS NULL
    """, (episode,)).fetchone()
    if not row:
        return
    person, theme, old = row
    value = max(0, min(100, old + delta))
    if value == old and not event:
        return
    db.execute("""
        UPDATE heart_trials SET severity=?,peak=max(peak,?),last_change=?,
            ended=CASE WHEN ?=0 THEN ? END,resolution=CASE WHEN ?=0 THEN ? END
        WHERE id=?
    """, (value, value, year, value, year, value, cause, episode))
    db.execute("""
        INSERT INTO heart_changes(episode,year,old_value,new_value,cause,event,supporter)
        VALUES(?,?,?,?,?,?,?)
    """, (episode, year, old, value, cause, event, supporter))
    if value == 0 or old < 65 <= value:
        state = 'resolved' if not value else 'acute'
        record(db, year, 'heart_' + state, person, f'{theme} #{episode}: {cause}')


def trigger(db, year, person, theme, amount, cause, event=None, counterpart=None):
    """Trigger.

    Parameters: db, year, person, theme, amount, cause, event, counterpart.
    """
    row = db.execute("""
        SELECT id FROM heart_trials WHERE person=? AND theme=? AND ended IS NULL
    """, (person, theme)).fetchone()
    if row:
        change(db, row[0], year, amount, cause, event)
        return
    episode = db.execute("""
        INSERT INTO heart_trials(person,theme,started,trigger_event,counterpart,severity,peak,last_change)
        VALUES(?,?,?,?,?,0,0,?)
    """, (person, theme, year, event, counterpart, year)).lastrowid
    change(db, episode, year, amount, cause, event)
    record(db, year, 'heart_trial', person, f'{theme} #{episode}: {cause}')


def pressure(db, person):
    """Pressure.

    Parameters: db, person.
    """
    values = db.execute("""
        SELECT severity FROM heart_trials WHERE person=? AND ended IS NULL
        ORDER BY severity DESC,id LIMIT 3
    """, (person,)).fetchall()
    return min(30, sum(row[0] // divisor for row, divisor in zip(values, (5, 10, 15))))


def witnessed(db, year):
    """Witnessed.

    Parameters: db, year.
    """
    for person, event, kind in db.execute("""SELECT
        e.person,
        e.id,
        e.kind
    FROM events e JOIN people p ON p.id=e.person
        WHERE e.year=? AND e.kind IN ('tribulation_setback','breakthrough')
            AND p.death IS NULL ORDER BY e.id
    """, (year,)).fetchall():
        if kind == 'tribulation_setback':
            trigger(db, year, person, 'doubt', 36, 'failed tribulation', event)
        else:
            for episode, theme in db.execute("""SELECT
                id,
                theme
            FROM heart_trials WHERE person=? AND ended IS NULL
                AND theme IN ('doubt','mortality') ORDER BY id
            """, (person,)).fetchall():
                change(db, episode, year, -100 if theme == 'mortality' else -45,
                       'successful breakthrough', event)
    for actor, target, event, action in db.execute("""SELECT
        d.actor,
        d.target,
        d.event,
        d.action
    FROM decisions d
        JOIN people p ON p.id=d.target
        WHERE d.year=? AND d.action IN ('betray','reconcile') AND d.event IS NOT NULL
            AND p.realm>0 AND p.death IS NULL ORDER BY d.id
    """, (year,)).fetchall():
        if action == 'betray':
            trigger(db, year, target, 'distrust', 28, f'betrayal by #{actor}', event, actor)
        else:
            for episode, in db.execute("""
                SELECT id FROM heart_trials WHERE person=? AND theme='distrust'
                    AND counterpart=? AND ended IS NULL
            """, (target, actor)).fetchall():
                change(db, episode, year, -35, 'reconciliation', event, actor)
    # Restrict loss to local relationships. Remote deaths require news delivery.
    for person, lost, event in db.execute("""SELECT
        r.actor,
        r.target,
        e.id
    FROM events e
        JOIN relationships r ON r.target=e.person
        JOIN people p ON p.id=r.actor JOIN people q ON q.id=r.target
        WHERE e.year=? AND e.kind='death' AND q.death=? AND p.death IS NULL
            AND p.realm>0 AND p.home=q.home AND r.affection>=65 AND r.trust>=55
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person IN (p.id,q.id))
        ORDER BY e.id,r.actor
    """, (year, year)).fetchall():
        trigger(db, year, person, 'grief', 24, f'lost companion #{lost}', event, lost)


def mortality(db, year):
    """Mortality.

    Parameters: db, year.
    """
    rows = db.execute("""
        SELECT p.id,p.birth+p.lifespan-?,p.ambition,p.progress,p.realm
        FROM people p WHERE p.death IS NULL AND p.realm>0 AND p.birth+p.lifespan<=?+12
        AND NOT EXISTS(SELECT 1 FROM heart_trials h WHERE h.person=p.id
            AND h.theme='mortality' AND (h.ended IS NULL OR h.ended>?-4))
        ORDER BY p.id
    """, (year, year, year)).fetchall()
    for person, left, ambition, progress, realm in rows:
        gap = max(0, (realm + 1) * 100 - progress)
        stress = min(85, 12 + ambition // 4 + max(0, 12 - left) * 3 + min(12, gap // 20))
        trigger(db, year, person, 'mortality', stress, 'declining vitality near lifespan limit')


def supporter(db, person):
    """Supporter.

    Parameters: db, person.
    """
    row = db.execute("""
        SELECT r.target FROM relationships r JOIN relationships s
            ON s.actor=r.target AND s.target=r.actor
        JOIN people p ON p.id=r.actor JOIN people q ON q.id=r.target
        WHERE r.actor=? AND p.home=q.home AND q.death IS NULL
            AND r.trust>=55 AND s.affection>=45 AND s.resentment<30
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person IN (p.id,q.id))
        ORDER BY r.trust+s.affection DESC,r.target LIMIT 1
    """, (person,)).fetchone()
    return row[0] if row else None


def recover(db, year):
    """Recover.

    Parameters: db, year.
    """
    db.execute("""
        UPDATE heart_trials SET ended=?,resolution='death'
        WHERE ended IS NULL AND person IN (SELECT id FROM people WHERE death IS NOT NULL)
    """, (year,))
    for episode, person, theme, mind, left in db.execute("""
        SELECT h.id,h.person,h.theme,p.comprehension,p.birth+p.lifespan-?
        FROM heart_trials h JOIN people p ON p.id=h.person
        WHERE h.ended IS NULL AND h.last_change<? ORDER BY h.id
    """, (year, year)).fetchall():
        if theme == 'mortality' and left <= 12:
            change(db, episode, year, 4, 'another year of declining vitality')
        else:
            friend = supporter(db, person)
            recovery = 1 + mind // 35 + (3 if friend else 0)
            change(db, episode, year, -recovery, 'companionship' if friend else 'passage of time',
                   supporter=friend)


def plan(world, year):
    """Plan.

    Parameters: world, year.
    """
    db = world.db
    recover(db, year)
    witnessed(db, year)
    mortality(db, year)
    rows = db.execute("""
        SELECT h.id,h.person,h.theme,h.severity,p.home,p.ambition,p.progress,p.realm,
            p.birth+p.lifespan-?
        FROM heart_trials h JOIN people p ON p.id=h.person
        WHERE h.ended IS NULL AND h.severity>=25 AND p.death IS NULL
            AND NOT EXISTS(SELECT 1 FROM cultivation_regimens WHERE person=p.id AND ended IS NULL)
        ORDER BY h.severity DESC,h.id
    """, (year,)).fetchall()
    seen = set()
    for episode, person, theme, severity, site, ambition, progress, realm, left in rows:
        if person in seen:
            continue
        seen.add(person)
        if theme == 'mortality' and ambition >= 60 and realm < 10 and left > 1:
            if progress >= 100 * (realm + 1):
                continue
            activity = 'desperate cultivation'
            cost = 6
        else:
            activity = 'reflection'
            cost = 0
        tasks.start(
            db, actor=person, site=site, activity=activity, slot='inner practice',
            now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR,
            context={'episode': episode, 'realm': realm}, qi=cost,
            motive=f'{theme} at severity {severity}', capacity=10,
        )


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    episode = order.context['episode']
    person = order.actor
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        h.severity,
        p.comprehension,
        p.realm,
        p.ambition
    FROM heart_trials h JOIN people p ON p.id=h.person
        WHERE h.id=? AND h.person=? AND h.ended IS NULL
    """, (episode, person)).fetchone()
    if not row or row[2] != order.context['realm']:
        return tasks.Outcome('circumstances changed', 'interrupted', 0)
    severity, mind, realm, ambition = row
    if order.activity == 'reflection':
        friend = supporter(db, person)
        relief = 10 + mind // 6 + (10 if friend else 0)
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='mortal_anchors'"
        ).fetchone():
            if db.execute(
                'SELECT 1 FROM mortal_anchors WHERE person=? AND ended IS NULL LIMIT 1',
                (person,),
            ).fetchone():
                relief += 5
        change(db, episode, year, -relief, 'guided reflection' if friend else 'reflection',
               supporter=friend)
        return tasks.Outcome(f'eased episode #{episode} by {min(relief, severity)}')
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    roll = rng_for(seed, 'lifespan panic', person, year).randrange(100)
    danger = max(5, min(80, severity // 2 + ambition // 5 - mind // 4))
    strain = 16 if roll < danger else 7
    db.execute("""
        UPDATE cultivation_foundations SET strain=min(100,strain+?) WHERE person=?
    """, (strain, person))
    if roll < danger:
        change(db, episode, year, 12, 'overexertion')
        return tasks.Outcome(f'overexertion, strain +{strain}', 'failed')
    gain = 12 + ambition // 5
    db.execute('UPDATE people SET progress=progress+? WHERE id=?', (gain, person))
    return tasks.Outcome(f'progress +{gain}, strain +{strain}')


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    print(f'Current trial penalty {pressure(db, person)}')
    for episode, theme, start, severity, peak, end, cause, source in db.execute("""SELECT
        id,
        theme,
        started,
        severity,
        peak,
        ended,
        resolution,
        trigger_event
    FROM heart_trials WHERE person=? ORDER BY started DESC,id DESC LIMIT 10 OFFSET ?
    """, (person, (page - 1) * 10)):
        state = f'ended {end} ({cause})' if end is not None else 'active'
        print(f'#{episode} {theme} since {start} | {severity}, peak {peak} | {state}')
        if source:
            print(f'  Source event #{source}')
        for year, before, after, reason, friend in db.execute("""SELECT
            year,
            old_value,
            new_value,
            cause,
            supporter
        FROM heart_changes
            WHERE episode=? ORDER BY year DESC,id DESC LIMIT 6
        """, (episode,)):
            print(f'  {year}: {before} to {after} | {reason}' +
                  (f' with #{friend}' if friend else ''))
