"""Construct and puppet operational worklogs, charge drain, wear, and maintenance.

Implements Sections 021, 056, and 104 of the Mandate of Eternity specification:
- Records explicit operational cycles (`construct_worklogs`) for tracked
  constructs with charge consumption, mechanical wear, and maintenance costs
  debited from `settlement_economy.treasury`.
- Transitions worn units to `broken` until repaired rather than running
  autonomous labor forever for free.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE construct_units(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    unit_kind TEXT NOT NULL CHECK(unit_kind IN ('hauler','harvester','sentry','scribe_arm')),
    charge_pct INTEGER NOT NULL CHECK(charge_pct BETWEEN 0 AND 100),
    integrity_pct INTEGER NOT NULL CHECK(integrity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','charging','broken')),
    built_year INTEGER NOT NULL
);
CREATE TABLE construct_worklogs(
    id INTEGER PRIMARY KEY,
    unit INTEGER NOT NULL REFERENCES construct_units(id),
    year INTEGER NOT NULL,
    tasks_done INTEGER NOT NULL CHECK(tasks_done>=0),
    charge_spent INTEGER NOT NULL CHECK(charge_spent>=0),
    outcome TEXT NOT NULL CHECK(outcome IN ('worked','recharged','repaired','halted_broken'))
);
CREATE INDEX cu_by_site_status ON construct_units(settlement,status);
CREATE INDEX cw_by_unit_yr ON construct_worklogs(unit,year DESC,id DESC);
"""

KINDS = ('hauler', 'harvester', 'sentry', 'scribe_arm')


@dataclass(frozen=True)
class UnitPulse:
    """Compact summary of a construct's annual work cycle."""
    tasks_done: int
    outcome: str


def settlement_guard_support(db, settlement):
    """Return support from charged, intact sentry constructs at a settlement."""
    row = db.execute(
        '''SELECT count(*),coalesce(avg(integrity_pct),0)
           FROM construct_units
           WHERE settlement=? AND unit_kind='sentry' AND status='active'
             AND charge_pct>=25 AND integrity_pct>=40''',
        (settlement,),
    ).fetchone()
    if not row or not row[0]:
        return 0
    return min(12, row[0] * 3 + int((row[1] or 0) // 34))


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_constructs(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 10').fetchall()
    for (site_id,) in sites:
        cnt = db.execute(
            'SELECT count(*) FROM construct_units WHERE settlement=?', (site_id,)
        ).fetchone()[0]
        if cnt < 2:
            rng = rng_for(seed, 'construct-build', site_id, year)
            db.execute(
                '''INSERT INTO construct_units(settlement,unit_kind,charge_pct,integrity_pct,status,built_year)
                   VALUES(?,?,90,95,'active',?)''',
                (site_id, KINDS[rng.randrange(len(KINDS))], year),
            )
    has_se = _has_table(db, 'settlement_economy')
    rows = db.execute(
        'SELECT id,settlement,charge_pct,integrity_pct,status FROM construct_units ORDER BY id LIMIT 32'
    ).fetchall()
    for uid, site_id, charge, integ, status in rows:
        rng = rng_for(seed, 'construct-work', uid, year)
        if status == 'broken':
            paid = (not has_se) or bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=6',
                    (site_id,),
                ).rowcount
            )
            if paid:
                db.execute(
                    "UPDATE construct_units SET integrity_pct=75,charge_pct=60,status='active' WHERE id=?",
                    (uid,),
                )
                db.execute(
                    '''INSERT INTO construct_worklogs(unit,year,tasks_done,charge_spent,outcome)
                       VALUES(?,?,0,0,'repaired')''',
                    (uid, year),
                )
            else:
                db.execute(
                    '''INSERT INTO construct_worklogs(unit,year,tasks_done,charge_spent,outcome)
                       VALUES(?,?,0,0,'halted_broken')''',
                    (uid, year),
                )
            continue
        if charge < 25:
            db.execute(
                "UPDATE construct_units SET charge_pct=?,status='active' WHERE id=?",
                (min(100, charge + 55), uid),
            )
            db.execute(
                '''INSERT INTO construct_worklogs(unit,year,tasks_done,charge_spent,outcome)
                   VALUES(?,?,0,0,'recharged')''',
                (uid, year),
            )
            continue
        spent = 12 + rng.randrange(15)
        wear = 4 + rng.randrange(8)
        new_c = max(0, charge - spent)
        new_i = max(0, integ - wear)
        tasks = 2 + rng.randrange(4)
        new_st = 'broken' if new_i < 20 else ('charging' if new_c < 20 else 'active')
        db.execute(
            'UPDATE construct_units SET charge_pct=?,integrity_pct=?,status=? WHERE id=?',
            (new_c, new_i, new_st, uid),
        )
        db.execute(
            '''INSERT INTO construct_worklogs(unit,year,tasks_done,charge_spent,outcome)
               VALUES(?,?,?,?,'worked')''',
            (uid, year, tasks, spent),
        )


def step(world, year):
    if not rules.get(world.db, 'construct-worklogs-enabled'):
        return
    _step_constructs(world.db, year, world.seed)


def inspect(db, page=1):
    """Display autonomous construct units, charge, integrity, and status."""
    for uid, site_id, kind, charge, integ, status, by in page_rows(
        db,
        '''SELECT id,settlement,unit_kind,charge_pct,integrity_pct,status,built_year
           FROM construct_units ORDER BY status='broken' DESC,id''',
        (),
        page,
    ):
        print(
            f'Construct #{uid} | site #{site_id} ({kind}, yr {by}) | '
            f'chg {charge}% int {integ}% | {status}'
        )
