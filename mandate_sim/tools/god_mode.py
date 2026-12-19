"""Optional audited god-mode interventions (disabled by default)."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record
from mandate_sim.world import rules

SCHEMA = """
CREATE TABLE god_interventions(
    id INTEGER PRIMARY KEY,
    year INTEGER NOT NULL,
    tick INTEGER NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('adjust_qi','grant_coin','adjust_lifespan')),
    target_type TEXT NOT NULL CHECK(target_type IN ('settlement','person')),
    target_id INTEGER NOT NULL,
    delta INTEGER NOT NULL,
    before_value INTEGER NOT NULL,
    after_value INTEGER NOT NULL,
    reason TEXT NOT NULL,
    event INTEGER REFERENCES events(id)
);
CREATE INDEX god_interventions_by_year ON god_interventions(year DESC,id DESC);
"""


def _require_enabled(db):
    """Require enabled.

    Parameters: db.
    """
    if not rules.get(db, 'god-mode'):
        raise ValueError('God mode is disabled. Enable it explicitly with: setting god-mode 1')


def adjust_qi(world, site_id, delta, reason):
    """Adjust qi.

    Parameters: world, site_id, delta, reason.
    """
    db = world.db
    _require_enabled(db)
    if not -50 <= delta <= 50 or delta == 0:
        raise ValueError('Qi delta must be between -50 and 50 (non-zero).')
    reason = reason.strip()
    if not reason:
        raise ValueError('Provide a short reason for the audited intervention.')
    with db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT qi FROM settlements WHERE id=?', (site_id,)).fetchone()
        if not row:
            raise ValueError(f'Unknown settlement #{site_id}.')
        before = row[0]
        after = max(0, min(100, before + delta))
        db.execute('UPDATE settlements SET qi=? WHERE id=?', (after, site_id))
        ev = record(db, world.year, 'god_intervention', None,
                    f'god-mode adjust_qi on settlement #{site_id}: {before}->{after} ({reason})')
        db.execute(
            '''INSERT INTO god_interventions
            (year,tick,action,target_type,target_id,delta,before_value,after_value,reason,event)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',
            (world.year, world.day_tick, 'adjust_qi', 'settlement',
             site_id, delta, before, after, reason, ev),
        )
    print(f'Recorded god-mode intervention: settlement #{site_id} qi {before} -> {after}.')


def adjust_lifespan(world, person_id, delta, reason):
    """Adjust lifespan.

    Parameters: world, person_id, delta, reason.
    """
    db = world.db
    _require_enabled(db)
    if not -100 <= delta <= 500 or delta == 0:
        raise ValueError('Lifespan delta must be between -100 and 500 years (non-zero).')
    reason = reason.strip()
    if not reason:
        raise ValueError('Provide a short reason for the audited intervention.')
    with db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT lifespan,death FROM people WHERE id=?', (person_id,)).fetchone()
        if not row:
            raise ValueError(f'Unknown person #{person_id}.')
        if row[1] is not None:
            raise ValueError(
                'Cannot alter lifespan of a deceased person; historical deaths remain immutable.')
        before = row[0]
        after = max(1, before + delta)
        db.execute('UPDATE people SET lifespan=? WHERE id=?', (after, person_id))
        from mandate_sim.runtime import scheduler
        scheduler.reconcile_natural_deaths(db, world.day_tick)
        ev = record(db, world.year, 'god_intervention', person_id,
                    f'god-mode adjust_lifespan on person #{person_id}: {before}->{after} ({reason})')
        db.execute(
            '''INSERT INTO god_interventions
            (year,tick,action,target_type,target_id,delta,before_value,after_value,reason,event)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',
            (world.year, world.day_tick, 'adjust_lifespan',
             'person', person_id, delta, before, after, reason, ev),
        )
    print(f'Recorded god-mode intervention: person #{person_id} lifespan {before} -> {after}.')


def grant_coin(world, settlement_id, delta, reason):
    """Grant coin.

    Parameters: world, settlement_id, delta, reason.
    """
    db = world.db
    _require_enabled(db)
    if not -10000 <= delta <= 10000 or delta == 0:
        raise ValueError('Coin delta must be between -10000 and 10000 (non-zero).')
    reason = reason.strip()
    if not reason:
        raise ValueError('Provide a short reason for the audited intervention.')
    with db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?',
                         (settlement_id,)).fetchone()
        if not row:
            raise ValueError(f'No treasury found for settlement #{settlement_id}.')
        before = row[0]
        after = max(0, before + delta)
        db.execute('UPDATE settlement_economy SET treasury=? WHERE settlement=?',
                   (after, settlement_id))
        ev = record(db, world.year, 'god_intervention', None,
                    f'god-mode grant_coin on settlement #{settlement_id}: {before}->{after} ({reason})')
        db.execute(
            '''INSERT INTO god_interventions
            (year,tick,action,target_type,target_id,delta,before_value,after_value,reason,event)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',
            (world.year, world.day_tick, 'grant_coin', 'settlement',
             settlement_id, delta, before, after, reason, ev),
        )
    print(
        f'Recorded god-mode intervention: settlement #{settlement_id} treasury {before} -> {after}.')


def command(world, args):
    """Command.

    Parameters: world, args.
    """
    if not args:
        print('Usage: god adjust-qi SITE DELTA REASON | god grant-coin SITE DELTA REASON | god adjust-lifespan PERSON DELTA REASON')
        return
    sub = args[0].lower()
    if len(args) < 4:
        raise ValueError(f'Use god {sub} TARGET_ID DELTA REASON')
    target_id = int(args[1])
    delta = int(args[2])
    reason = ' '.join(args[3:])
    if sub == 'adjust-qi':
        adjust_qi(world, target_id, delta, reason)
    elif sub == 'grant-coin':
        grant_coin(world, target_id, delta, reason)
    elif sub == 'adjust-lifespan':
        adjust_lifespan(world, target_id, delta, reason)
    else:
        raise ValueError('Unknown god-mode action. Use adjust-qi, grant-coin, or adjust-lifespan.')


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for iid, yr, tick, act, ttype, tid, before, after, reason in page_rows(
        db,
        '''SELECT id,year,tick,action,target_type,target_id,before_value,after_value,reason
        FROM god_interventions ORDER BY id DESC''',
        (),
        page,
    ):
        print(f'  #{iid} year {yr} (tick {tick:,}) | {act} {ttype}#{tid}: {before} -> {after} | {reason}')
