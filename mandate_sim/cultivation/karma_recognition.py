"""Karma ledger and ascension eligibility recognition tracker.

Implements Section 91 of the Mandate of Eternity specification:
- Separates accumulated merit/debt deeds from public reputation so karmic
  balance derives from actual simulated acts (teaching, healing, civic aid,
  or unpaid obligations).
- Evaluates ascension readiness alongside `breakthrough_assessments` and
  `continuity_anchors` without granting plot armor.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE karma_accounts(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    updated_year INTEGER NOT NULL,
    merit_points INTEGER NOT NULL DEFAULT 0 CHECK(merit_points>=0),
    debt_points INTEGER NOT NULL DEFAULT 0 CHECK(debt_points>=0),
    net_karma INTEGER NOT NULL DEFAULT 0,
    ascension_tier TEXT NOT NULL CHECK(ascension_tier IN ('unassessed','mortal_bound','contender','eligible','burdened'))
);
CREATE INDEX karma_by_tier ON karma_accounts(ascension_tier,net_karma DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_karma(db, year):
    """Recompute karmic balances and ascension eligibility for active cultivators."""
    people = db.execute(
        '''SELECT id,realm FROM people
           WHERE death IS NULL AND realm>=1 ORDER BY realm DESC,id LIMIT 32'''
    ).fetchall()
    for pid, realm in people:
        merit = 0
        debt = 0
        if _has_table(db, 'insight_seminars'):
            taught = db.execute(
                "SELECT count(*) FROM insight_seminars WHERE mentor=? AND outcome IN ('mastered','advanced')",
                (pid,),
            ).fetchone()[0]
            merit += taught * 3
        if _has_table(db, 'household_budgets'):
            hb = db.execute(
                'SELECT solvency,debt FROM household_budgets WHERE head_person=?', (pid,)
            ).fetchone()
            if hb and hb[0] == 'distressed':
                debt += min(20, hb[1])
        if _has_table(db, 'continuity_anchors'):
            ca = db.execute(
                'SELECT continuity_score FROM continuity_anchors WHERE person=?', (pid,)
            ).fetchone()
            if ca and ca[0] >= 80:
                merit += 4
            elif ca and ca[0] < 40:
                debt += 6

        net = merit - debt
        ready_bt = False
        if _has_table(db, 'breakthrough_assessments'):
            bt = db.execute(
                '''SELECT verdict FROM breakthrough_assessments
                   WHERE person=? ORDER BY year DESC,id DESC LIMIT 1''',
                (pid,),
            ).fetchone()
            ready_bt = bool(bt and bt[0] == 'ready')

        if net < -5:
            tier = 'burdened'
        elif realm >= 8 and ready_bt and net >= 6:
            tier = 'eligible'
        elif realm >= 4 and net >= 2:
            tier = 'contender'
        else:
            tier = 'mortal_bound'

        db.execute(
            '''INSERT INTO karma_accounts
               (person,updated_year,merit_points,debt_points,net_karma,ascension_tier)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(person) DO UPDATE SET
                 updated_year=excluded.updated_year,
                 merit_points=excluded.merit_points,
                 debt_points=excluded.debt_points,
                 net_karma=excluded.net_karma,
                 ascension_tier=excluded.ascension_tier''',
            (pid, year, merit, debt, net, tier),
        )


def step(world, year):
    if not rules.get(world.db, 'karma-recognition-enabled'):
        return
    step_karma(world.db, year)


def inspect(db, page=1):
    for pid, yr, merit, debt, net, tier in page_rows(
        db,
        '''SELECT person,updated_year,merit_points,debt_points,net_karma,ascension_tier
           FROM karma_accounts ORDER BY net_karma DESC,person''',
        (),
        page,
    ):
        print(
            f'Karma #{pid} [{tier}] yr {yr} | net {net:+d} (+{merit}/-{debt})'
        )
