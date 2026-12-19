"""Enduring institutional traditions, doctrines, and charter continuity tracking.

Implements Section 75 of the Mandate of Eternity specification:
- Records institutional traditions adopted by active organizations (`sect`,
  `guild`, `clan`, `academy`), tracking adherence, streak years, and survival
  across leadership transitions.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE institutional_traditions(
    id INTEGER PRIMARY KEY,
    organization INTEGER NOT NULL REFERENCES organizations(id),
    adopted_year INTEGER NOT NULL,
    tradition_kind TEXT NOT NULL CHECK(tradition_kind IN (
        'open_lecture','scripture_vigil','apprentice_oath','craft_audit','charity_tithe'
    )),
    adherence INTEGER NOT NULL DEFAULT 72 CHECK(adherence BETWEEN 0 AND 100),
    streak_years INTEGER NOT NULL DEFAULT 1 CHECK(streak_years>=0),
    status TEXT NOT NULL CHECK(status IN ('living','waning','lapsed')),
    UNIQUE(organization,tradition_kind)
);
CREATE INDEX inst_trad_by_org ON institutional_traditions(organization,status);
"""

KINDS = ('open_lecture', 'scripture_vigil', 'apprentice_oath', 'craft_audit', 'charity_tithe')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_traditions(db, year, seed):
    """Adopt new traditions in living organizations and track annual adherence."""
    orgs = db.execute(
        'SELECT id FROM organizations WHERE dissolved IS NULL ORDER BY id LIMIT 24'
    ).fetchall()
    for (oid,) in orgs:
        rng = rng_for(seed, 'inst-trad-new', oid, year)
        if rng.randrange(100) >= 18:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        db.execute(
            '''INSERT OR IGNORE INTO institutional_traditions
               (organization,adopted_year,tradition_kind,adherence,streak_years,status)
               VALUES(?,?,?,72,1,'living')''',
            (oid, year, kind),
        )

    rows = db.execute(
        '''SELECT t.id,t.organization,t.adherence,t.streak_years,o.dissolved
           FROM institutional_traditions t JOIN organizations o ON o.id=t.organization
           WHERE t.status<>'lapsed' ORDER BY t.id'''
    ).fetchall()
    for tid, oid, adh, streak, dissolved in rows:
        if dissolved is not None:
            db.execute(
                "UPDATE institutional_traditions SET status='lapsed',streak_years=0 WHERE id=?",
                (tid,),
            )
            continue
        rng = rng_for(seed, 'inst-trad-step', tid, year)
        gov_bonus = 0
        if _has_table(db, 'org_governance_snapshots'):
            gr = db.execute(
                '''SELECT stability FROM org_governance_snapshots
                   WHERE organization=? ORDER BY year DESC LIMIT 1''',
                (oid,),
            ).fetchone()
            if gr:
                gov_bonus = 10 if gr[0] == 'secure' else (-12 if gr[0] == 'critical' else 0)
        kept = rng.randrange(100) < max(15, min(95, 68 + gov_bonus))
        if kept:
            adh = min(100, adh + 2)
            streak += 1
        else:
            adh = max(0, adh - 7)
            streak = 0
        status = 'lapsed' if adh == 0 else ('waning' if adh < 38 else 'living')
        db.execute(
            '''UPDATE institutional_traditions
               SET adherence=?,streak_years=?,status=? WHERE id=?''',
            (adh, streak, status, tid),
        )


def step(world, year):
    if not rules.get(world.db, 'institutional-traditions-enabled'):
        return
    step_traditions(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for tid, oid, yr, kind, adh, streak, status in page_rows(
        db,
        '''SELECT id,organization,adopted_year,tradition_kind,adherence,streak_years,status
           FROM institutional_traditions ORDER BY streak_years DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Tradition #{tid} org #{oid} {kind} [{status}] '
            f'| adh {adh}% | streak {streak}y | adopted {yr}'
        )
