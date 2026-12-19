"""Innate aptitude traits, environmental expression, and stability tracking.

Implements Section 041 of the Mandate of Eternity specification:
- Models per-person aptitude vectors: elemental affinity, meridian elasticity,
  comprehension rate, and constitutional stability.
- Tracks how innate traits express (latent -> awakening -> expressed -> strained)
  under local qi richness, flowing `spirit_springs`, and `body_tempering_regimens`.
- Stores immutable awakening logs so observers can distinguish birth traits
  from acquired cultivation development.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE aptitude_profiles(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    recorded_year INTEGER NOT NULL,
    affinity TEXT NOT NULL CHECK(affinity IN ('wood','fire','earth','metal','water','balanced')),
    elasticity INTEGER NOT NULL CHECK(elasticity BETWEEN 10 AND 100),
    comprehension INTEGER NOT NULL CHECK(comprehension BETWEEN 10 AND 100),
    constitution INTEGER NOT NULL CHECK(constitution BETWEEN 10 AND 100),
    expression INTEGER NOT NULL DEFAULT 15 CHECK(expression BETWEEN 0 AND 100),
    stage TEXT NOT NULL CHECK(stage IN ('latent','awakening','expressed','strained'))
);
CREATE TABLE aptitude_events(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    event_kind TEXT NOT NULL CHECK(event_kind IN ('profiled','awakened','refined','strained')),
    delta INTEGER NOT NULL,
    note TEXT NOT NULL
);
CREATE INDEX apt_by_stage ON aptitude_profiles(stage,expression DESC);
CREATE INDEX apt_events_by_person ON aptitude_events(person,year DESC,id DESC);
"""

AFFINITIES = ('wood', 'fire', 'earth', 'metal', 'water', 'balanced')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _environment_boost(db, person, settlement):
    row = db.execute('SELECT qi FROM settlements WHERE id=?', (settlement,)).fetchone()
    qi = row[0] if row else 30
    boost = 3 if qi >= 60 else (1 if qi >= 40 else 0)
    if _has_table(db, 'spirit_springs'):
        sp = db.execute(
            "SELECT 1 FROM spirit_springs WHERE settlement=? AND status='flowing' LIMIT 1",
            (settlement,),
        ).fetchone()
        if sp:
            boost += 2
    if _has_table(db, 'body_tempering_regimens'):
        bt = db.execute(
            "SELECT status,strain FROM body_tempering_regimens WHERE person=?",
            (person,),
        ).fetchone()
        if bt and bt[0] == 'completed':
            boost += 3
        elif bt and bt[1] >= 70:
            boost -= 3
    return boost


def step_genetics(db, year, seed):
    """Profile new residents and evolve aptitude expression under environment signals."""
    new_people = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL
             AND NOT EXISTS (SELECT 1 FROM aptitude_profiles a WHERE a.person=people.id)
           ORDER BY realm DESC,id LIMIT 14'''
    ).fetchall()
    for pid, site, realm in new_people:
        rng = rng_for(seed, 'apt-profile', pid, year)
        aff = AFFINITIES[rng.randrange(len(AFFINITIES))]
        elast = 32 + rng.randrange(52)
        comp = 30 + rng.randrange(54)
        const = 35 + rng.randrange(50)
        expr = min(100, 12 + realm * 14 + rng.randrange(12))
        stage = 'expressed' if expr >= 65 else ('awakening' if expr >= 30 else 'latent')
        db.execute(
            '''INSERT OR IGNORE INTO aptitude_profiles
               (person,recorded_year,affinity,elasticity,comprehension,constitution,expression,stage)
               VALUES(?,?,?,?,?,?,?,?)''',
            (pid, year, aff, elast, comp, const, expr, stage),
        )
        db.execute(
            '''INSERT INTO aptitude_events(person,year,event_kind,delta,note)
               VALUES(?,?,'profiled',?,?)''',
            (pid, year, expr, f'Initial {aff} aptitude recorded at expression {expr}%.'),
        )

    rows = db.execute(
        '''SELECT a.person,p.home,a.elasticity,a.constitution,a.expression,a.stage,p.death
           FROM aptitude_profiles a JOIN people p ON p.id=a.person
           ORDER BY a.person LIMIT 48'''
    ).fetchall()
    for pid, site, elast, const, expr, old_stage, death in rows:
        if death is not None:
            continue
        boost = _environment_boost(db, pid, site)
        new_expr = max(0, min(100, expr + boost))
        if boost <= -3 and const < 45:
            new_stage = 'strained'
        elif new_expr >= 68:
            new_stage = 'expressed'
        elif new_expr >= 30:
            new_stage = 'awakening'
        else:
            new_stage = 'latent'
        db.execute(
            'UPDATE aptitude_profiles SET expression=?,stage=? WHERE person=?',
            (new_expr, new_stage, pid),
        )
        if new_stage != old_stage:
            kind = 'strained' if new_stage == 'strained' else ('awakened' if old_stage == 'latent' else 'refined')
            db.execute(
                '''INSERT INTO aptitude_events(person,year,event_kind,delta,note)
                   VALUES(?,?,?,?,?)''',
                (pid, year, kind, new_expr - expr, f'Expression transitioned {old_stage}->{new_stage}.'),
            )


def step(world, year):
    if not rules.get(world.db, 'genetics-expression-enabled'):
        return
    step_genetics(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for pid, aff, elast, comp, const, expr, stage, yr in page_rows(
        db,
        '''SELECT person,affinity,elasticity,comprehension,constitution,expression,stage,recorded_year
           FROM aptitude_profiles ORDER BY expression DESC,person''',
        (),
        page,
    ):
        print(
            f'Apt #{pid} {aff} [{stage}] | expr {expr}% '
            f'| el {elast} co {comp} cn {const} | yr {yr}'
        )
