"""Active ecological restoration projects for stressed habitats and depleted groves.

Implements Section 90 of the Mandate of Eternity specification:
- Opens funded restoration efforts on stressed/depleted `habitat_zones` and
  overcut `timber_yards`, drawing bounded treasury outlays.
- Advances recovery progress annually and lifts real `forage_index` /
  `grove_reserve` and reduces `disturbance` on completed milestones.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE site_restoration_projects(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    target_kind TEXT NOT NULL CHECK(target_kind IN ('habitat','timber_grove','watershed')),
    started_year INTEGER NOT NULL,
    completed_year INTEGER,
    progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
    funding_spent INTEGER NOT NULL DEFAULT 0 CHECK(funding_spent>=0),
    status TEXT NOT NULL CHECK(status IN ('active','completed','stalled'))
);
CREATE INDEX site_rest_by_status ON site_restoration_projects(status,settlement,id DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_restoration(db, year):
    """Start restoration projects where needed and advance active recovery efforts."""
    if _has_table(db, 'habitat_zones'):
        stressed = db.execute(
            '''SELECT DISTINCT settlement FROM habitat_zones
               WHERE status IN ('stressed','depleted') ORDER BY settlement LIMIT 6'''
        ).fetchall()
        for (site,) in stressed:
            exists = db.execute(
                '''SELECT 1 FROM site_restoration_projects
                   WHERE settlement=? AND target_kind='habitat' AND status IN ('active','stalled')''',
                (site,),
            ).fetchone()
            if not exists:
                db.execute(
                    '''INSERT INTO site_restoration_projects
                       (settlement,target_kind,started_year,progress,funding_spent,status)
                       VALUES(?,'habitat',?,0,0,'active')''',
                    (site, year),
                )

    if _has_table(db, 'timber_yards'):
        low_groves = db.execute(
            '''SELECT settlement FROM timber_yards
               WHERE status IN ('replanting','depleted') ORDER BY settlement LIMIT 6'''
        ).fetchall()
        for (site,) in low_groves:
            exists = db.execute(
                '''SELECT 1 FROM site_restoration_projects
                   WHERE settlement=? AND target_kind='timber_grove' AND status IN ('active','stalled')''',
                (site,),
            ).fetchone()
            if not exists:
                db.execute(
                    '''INSERT INTO site_restoration_projects
                       (settlement,target_kind,started_year,progress,funding_spent,status)
                       VALUES(?,'timber_grove',?,0,0,'active')''',
                    (site, year),
                )

    if _has_table(db, 'geomantic_recommendations'):
        for site, recommendation in db.execute('''SELECT settlement,id FROM geomantic_recommendations
            WHERE recommendation_kind='watershed_restoration' AND status='recommended' AND confidence>=45
            ORDER BY score DESC,id LIMIT 6''').fetchall():
            exists = db.execute('''SELECT 1 FROM site_restoration_projects WHERE settlement=?
                AND target_kind='watershed' AND status IN ('active','stalled')''', (site,)).fetchone()
            if not exists:
                project = db.execute('''INSERT INTO site_restoration_projects
                    (settlement,target_kind,started_year,progress,funding_spent,status) VALUES(?,'watershed',?,0,0,'active')''', (site, year))
                db.execute("UPDATE geomantic_recommendations SET status='adopted' WHERE id=?", (recommendation,))
                db.execute('''INSERT OR IGNORE INTO geomantic_recommendation_outcomes
                    (recommendation,outcome_year,outcome_kind,linked_id,detail) VALUES(?,?,?,?,?)''',
                    (recommendation, year, 'restoration_opened', project.lastrowid,
                     'survey recommendation opened a funded watershed recovery project'))

    active = db.execute(
        '''SELECT id,settlement,target_kind,progress,funding_spent
           FROM site_restoration_projects WHERE status IN ('active','stalled') ORDER BY id'''
    ).fetchall()
    for pid, site, kind, prog, spent in active:
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=12',
                (site,),
            ).rowcount
        )
        if not paid:
            db.execute(
                "UPDATE site_restoration_projects SET status='stalled' WHERE id=?", (pid,)
            )
            continue
        new_prog = min(100, prog + 20)
        spent += 1
        if kind == 'habitat' and _has_table(db, 'habitat_zones'):
            db.execute(
                '''UPDATE habitat_zones
                   SET forage_index=min(100,forage_index+6),
                       disturbance=max(0,disturbance-8)
                   WHERE settlement=?''',
                (site,),
            )
        elif kind == 'timber_grove' and _has_table(db, 'timber_yards'):
            db.execute(
                '''UPDATE timber_yards
                   SET grove_reserve=min(100,grove_reserve+8)
                   WHERE settlement=?''',
                (site,),
            )
        elif kind == 'watershed' and _has_table(db, 'field_sources'):
            db.execute('UPDATE field_sources SET condition=min(100,condition+5) WHERE site=?', (site,))
        if new_prog >= 100:
            db.execute(
                '''UPDATE site_restoration_projects
                   SET progress=100,funding_spent=?,completed_year=?,status='completed'
                   WHERE id=?''',
                (spent, year, pid),
            )
        else:
            db.execute(
                '''UPDATE site_restoration_projects
                   SET progress=?,funding_spent=?,status='active'
                   WHERE id=?''',
                (new_prog, spent, pid),
            )


def step(world, year):
    if not rules.get(world.db, 'site-restoration-enabled'):
        return
    step_restoration(world.db, year)


def inspect(db, page=1):
    for pid, site, kind, y0, y1, prog, spent, status in page_rows(
        db,
        '''SELECT id,settlement,target_kind,started_year,completed_year,progress,
                  funding_spent,status
           FROM site_restoration_projects ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'Restore #{pid} site #{site} {kind} [{status}] | {prog}% '
            f'| spent {spent} | {y0}->{y1 or "-"}'
        )
