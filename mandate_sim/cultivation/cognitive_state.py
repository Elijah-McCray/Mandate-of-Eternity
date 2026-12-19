"""Persistent psychological state model and cognitive-shift ledger.

Implements Section 029 of the Mandate of Eternity specification:
- Tracks durable mental clarity, resolve, fatigue, grief, and lifespan urgency
  for active cultivators and senior residents.
- Derives dominant behavioral drive (cultivation, recovery, stewardship,
  legacy, caution) directly from live world conditions rather than random tags.
- Records immutable transition rows whenever a person's dominant drive changes
  or fatigue/urgency crosses an action threshold.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE cognitive_profiles(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    updated_year INTEGER NOT NULL,
    clarity INTEGER NOT NULL DEFAULT 72 CHECK(clarity BETWEEN 0 AND 100),
    resolve INTEGER NOT NULL DEFAULT 68 CHECK(resolve BETWEEN 0 AND 100),
    fatigue INTEGER NOT NULL DEFAULT 18 CHECK(fatigue BETWEEN 0 AND 100),
    grief INTEGER NOT NULL DEFAULT 0 CHECK(grief BETWEEN 0 AND 100),
    urgency INTEGER NOT NULL DEFAULT 12 CHECK(urgency BETWEEN 0 AND 100),
    dominant_drive TEXT NOT NULL CHECK(dominant_drive IN ('cultivation','recovery','stewardship','legacy','caution'))
);
CREATE TABLE cognitive_shifts(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    old_drive TEXT NOT NULL,
    new_drive TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX cog_shifts_by_person ON cognitive_shifts(person,year DESC,id DESC);
CREATE INDEX cog_profiles_by_drive ON cognitive_profiles(dominant_drive,updated_year DESC);
"""


@dataclass(frozen=True)
class MindDelta:
    clarity: int
    resolve: int
    fatigue: int
    grief: int
    urgency: int
    drive: str
    reason_code: str
    detail: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _clamp(val):
    return max(0, min(100, int(val)))


def _choose_drive(clarity, resolve, fatigue, grief, urgency):
    if fatigue >= 72 or grief >= 65:
        return 'recovery', 'HIGH_STRAIN_OR_GRIEF', f'Fatigue {fatigue}% / grief {grief}% triggers recovery.'
    if urgency >= 75:
        return 'legacy', 'LIFESPAN_URGENCY', f'Urgency {urgency}% shifts focus toward legacy.'
    if clarity < 38:
        return 'caution', 'LOW_CLARITY', f'Clarity {clarity}% favors defensive caution.'
    if resolve >= 74 and clarity >= 62:
        return 'cultivation', 'HIGH_RESOLVE', f'Resolve {resolve}% and clarity {clarity}% drive advancement.'
    return 'stewardship', 'BALANCED_DUTY', f'Balanced state (resolve {resolve}%, clarity {clarity}%).'


def compute_mind_state(db, person, settlement, age, lifespan, realm, current):
    """Derive next annual psychological state from live world signals."""
    clarity, resolve, fatigue, grief, urgency, old_drive = current
    life_ratio = (age * 100) // max(1, lifespan)
    target_urgency = max(5, min(100, int((life_ratio - 30) * 1.45)))
    urgency = (urgency * 2 + target_urgency) // 3

    d_clarity = 1 if realm >= 1 else 0
    d_resolve = 0
    d_fatigue = -2
    d_grief = -3

    if _has_table(db, 'meditation_halls'):
        has_hall = db.execute(
            "SELECT 1 FROM meditation_halls WHERE settlement=? AND status='open' LIMIT 1",
            (settlement,),
        ).fetchone()
        if has_hall:
            d_clarity += 3
            d_fatigue -= 3

    if _has_table(db, 'infirmary_cases'):
        sick = db.execute(
            '''SELECT max(severity) FROM infirmary_cases
               WHERE person=? AND outcome IN ('admitted','chronic')''',
            (person,),
        ).fetchone()[0]
        if sick:
            d_fatigue += 6 + sick * 3
            d_clarity -= 3 + sick

    if _has_table(db, 'lineage_rites'):
        kept = db.execute(
            "SELECT 1 FROM lineage_rites WHERE settlement=? AND status='kept' LIMIT 1",
            (settlement,),
        ).fetchone()
        if kept:
            d_resolve += 2
            d_grief -= 2

    if _has_table(db, 'body_tempering_regimens'):
        bt = db.execute(
            'SELECT strain,status FROM body_tempering_regimens WHERE person=?',
            (person,),
        ).fetchone()
        if bt and bt[1] == 'active' and bt[0] >= 55:
            d_fatigue += 5

    if _has_table(db, 'dao_pavilions'):
        pav = db.execute(
            "SELECT 1 FROM dao_pavilions WHERE settlement=? AND status='open' LIMIT 1",
            (settlement,),
        ).fetchone()
        if pav:
            d_clarity += 2
            d_resolve += 1

    if _has_table(db, 'household_budgets'):
        hb = db.execute(
            'SELECT solvency FROM household_budgets WHERE head_person=?',
            (person,),
        ).fetchone()
        if hb:
            if hb[0] == 'distressed':
                d_fatigue += 6
                d_clarity -= 2
                urgency += 5
            elif hb[0] == 'tight':
                d_fatigue += 2
                urgency += 2

    # Recent drive-shift memories create multi-year psychological persistence.
    if _has_table(db, 'cognitive_shifts'):
        mem = db.execute(
            '''SELECT new_drive,reason_code FROM cognitive_shifts
               WHERE person=? ORDER BY year DESC,id DESC LIMIT 1''',
            (person,),
        ).fetchone()
        if mem:
            if mem[0] == 'recovery' and mem[1] == 'HIGH_STRAIN_OR_GRIEF':
                d_grief += 1
                d_resolve -= 1
            elif mem[0] == 'cultivation':
                d_resolve += 1

    new_clarity = _clamp(clarity + d_clarity)
    new_resolve = _clamp(resolve + d_resolve)
    new_fatigue = _clamp(fatigue + d_fatigue)
    new_grief = _clamp(grief + d_grief)
    new_urgency = _clamp(urgency)
    drive, reason_code, detail = _choose_drive(
        new_clarity, new_resolve, new_fatigue, new_grief, new_urgency
    )
    return MindDelta(
        clarity=new_clarity,
        resolve=new_resolve,
        fatigue=new_fatigue,
        grief=new_grief,
        urgency=new_urgency,
        drive=drive,
        reason_code=reason_code,
        detail=detail,
    )


def step_minds(db, year):
    """Update cognitive profiles for up to 32 active residents each year."""
    rows = db.execute(
        '''SELECT id,home,(?-birth) AS age,lifespan,realm FROM people
           WHERE death IS NULL AND realm>=1
           ORDER BY realm DESC,id LIMIT 32''',
        (year,),
    ).fetchall()
    for pid, site, age, lifespan, realm in rows:
        existing = db.execute(
            '''SELECT clarity,resolve,fatigue,grief,urgency,dominant_drive
               FROM cognitive_profiles WHERE person=?''',
            (pid,),
        ).fetchone()
        if existing is None:
            current = (72, 68, 18, 0, 12, 'stewardship')
            old_drive = 'stewardship'
        else:
            current = existing
            old_drive = existing[5]

        delta = compute_mind_state(db, pid, site, age, lifespan, realm, current)
        db.execute(
            '''INSERT INTO cognitive_profiles
               (person,updated_year,clarity,resolve,fatigue,grief,urgency,dominant_drive)
               VALUES(?,?,?,?,?,?,?,?)
               ON CONFLICT(person) DO UPDATE SET
                 updated_year=excluded.updated_year,
                 clarity=excluded.clarity,
                 resolve=excluded.resolve,
                 fatigue=excluded.fatigue,
                 grief=excluded.grief,
                 urgency=excluded.urgency,
                 dominant_drive=excluded.dominant_drive''',
            (
                pid, year, delta.clarity, delta.resolve,
                delta.fatigue, delta.grief, delta.urgency, delta.drive,
            ),
        )
        if existing is not None and delta.drive != old_drive:
            db.execute(
                '''INSERT INTO cognitive_shifts(person,year,old_drive,new_drive,reason_code,detail)
                   VALUES(?,?,?,?,?,?)''',
                (pid, year, old_drive, delta.drive, delta.reason_code, delta.detail),
            )


def step(world, year):
    if not rules.get(world.db, 'cognitive-state-enabled'):
        return
    step_minds(world.db, year)


def inspect(db, person=None, page=1):
    if person is not None:
        sql = '''SELECT person,updated_year,clarity,resolve,fatigue,grief,urgency,dominant_drive
                 FROM cognitive_profiles WHERE person=?'''
        args = (person,)
    else:
        sql = '''SELECT person,updated_year,clarity,resolve,fatigue,grief,urgency,dominant_drive
                 FROM cognitive_profiles ORDER BY urgency DESC,fatigue DESC,person'''
        args = ()
    for pid, yr, clar, res, fat, grief, urg, drive in page_rows(db, sql, args, page):
        print(
            f'Mind #{pid} [{drive}] yr {yr} | clar {clar}% res {res}% '
            f'fat {fat}% grief {grief}% urg {urg}%'
        )
