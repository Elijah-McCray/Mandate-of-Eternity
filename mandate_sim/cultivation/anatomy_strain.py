"""Spiritual anatomy strain, meridian blockage accumulation, and recovery logs.

Implements Sections 012, 042, and 086 of the Mandate of Eternity specification:
- Tracks per-person meridian load (`meridian_strain_records`) across living
  cultivators, separating healthy flow, elevated strain, blocked channels, and
  severe injury.
- Models natural recovery during restful years and penalty feedback into
  `breakthrough_pipeline.py` so forcing advancement through blocked meridians
  carries real mechanical consequences.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE meridian_strain_records(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    strain_load INTEGER NOT NULL DEFAULT 0 CHECK(strain_load BETWEEN 0 AND 100),
    blockage_count INTEGER NOT NULL DEFAULT 0 CHECK(blockage_count>=0),
    status TEXT NOT NULL CHECK(status IN ('clear','strained','blocked','injured')),
    updated_year INTEGER NOT NULL
);
CREATE TABLE meridian_recovery_logs(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    strain_before INTEGER NOT NULL CHECK(strain_before BETWEEN 0 AND 100),
    strain_after INTEGER NOT NULL CHECK(strain_after BETWEEN 0 AND 100),
    cause_code TEXT NOT NULL CHECK(cause_code IN ('PRACTICE_LOAD','BREAKTHROUGH_SHOCK','REST_RECOVERY','HEALING')),
    UNIQUE(person,year)
);
CREATE INDEX msr_by_status ON meridian_strain_records(status,strain_load DESC);
CREATE INDEX mrl_by_person_yr ON meridian_recovery_logs(person,year DESC);
"""


@dataclass(frozen=True)
class StrainState:
    """Compact anatomy load snapshot for breakthrough risk assessment."""
    load: int
    status: str


def _status_for(load):
    if load >= 80:
        return 'injured'
    if load >= 55:
        return 'blocked'
    if load >= 28:
        return 'strained'
    return 'clear'


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_strain(db, year, seed):
    people = db.execute(
        '''SELECT id,realm FROM people
           WHERE death IS NULL AND realm>=1
           ORDER BY realm DESC,id LIMIT 32'''
    ).fetchall()
    has_triage = _has_table(db, 'clinical_triage_records')
    for pid, realm in people:
        row = db.execute(
            'SELECT strain_load,blockage_count FROM meridian_strain_records WHERE person=?',
            (pid,),
        ).fetchone()
        before, blockages = row if row else (0, 0)
        rng = rng_for(seed, 'meridian-strain', pid, year)
        healed = False
        if has_triage:
            healed = bool(
                db.execute(
                    "SELECT 1 FROM clinical_triage_records t JOIN infirmary_cases c ON c.id=t.infirmary_case WHERE c.person=? AND c.outcome IN ('stabilized','recovered') AND c.resolved_year=? LIMIT 1",
                    (pid, year),
                ).fetchone()
            )
        roll = rng.randrange(100)
        if healed and before > 0:
            delta = -min(before, 14)
            cause = 'HEALING'
        elif roll < 28:
            delta = 4 + min(10, realm + rng.randrange(5))
            cause = 'PRACTICE_LOAD'
        elif roll < 33:
            delta = 12 + rng.randrange(10)
            cause = 'BREAKTHROUGH_SHOCK'
        else:
            delta = -min(before, 5)
            cause = 'REST_RECOVERY'
        after = max(0, min(100, before + delta))
        status = _status_for(after)
        new_blockages = blockages + (1 if status in ('blocked', 'injured') and before < 55 else 0)
        db.execute(
            '''INSERT INTO meridian_strain_records(person,strain_load,blockage_count,status,updated_year)
               VALUES(?,?,?,?,?)
               ON CONFLICT(person) DO UPDATE SET
                 strain_load=excluded.strain_load,
                 blockage_count=excluded.blockage_count,
                 status=excluded.status,
                 updated_year=excluded.updated_year''',
            (pid, after, new_blockages, status, year),
        )
        db.execute(
            '''INSERT OR IGNORE INTO meridian_recovery_logs
               (person,year,strain_before,strain_after,cause_code)
               VALUES(?,?,?,?,?)''',
            (pid, year, before, after, cause),
        )


def step(world, year):
    if not rules.get(world.db, 'anatomy-strain-enabled'):
        return
    _step_strain(world.db, year, world.seed)


def inspect(db, page=1):
    """Display cultivator meridian strain levels, blockages, and status."""
    for pid, load, blockages, status, yr in page_rows(
        db,
        '''SELECT person,strain_load,blockage_count,status,updated_year
           FROM meridian_strain_records ORDER BY strain_load DESC,person''',
        (),
        page,
    ):
        print(
            f'Person #{pid} | strain {load}/100 | blockages {blockages} | '
            f'{status} (yr {yr})'
        )
