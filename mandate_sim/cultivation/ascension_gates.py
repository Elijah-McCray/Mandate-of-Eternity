"""Staged ascension gate reservations, transition trials, and immutable receipts.

Implements Sections 019, 071, and 091 of the Mandate of Eternity specification:
- Models high-realm ascension attempts (`ascension_attempts`) through explicit
  stages: `prepare` -> `gate_reserved` -> `transition` -> `ascended` /
  `repelled` / `aborted`.
- Enforces exclusive gate reservations (`one_active_ascension_person`) and logs
  an immutable `ascension_receipts` row for every terminal outcome.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ascension_attempts(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    started_year INTEGER NOT NULL,
    updated_year INTEGER NOT NULL,
    stage TEXT NOT NULL CHECK(stage IN ('prepare','gate_reserved','transition','ascended','repelled','aborted')),
    readiness_score INTEGER NOT NULL CHECK(readiness_score BETWEEN 0 AND 100),
    estate_settled INTEGER NOT NULL DEFAULT 0 CHECK(estate_settled IN (0,1))
);
CREATE UNIQUE INDEX one_active_ascension_person
    ON ascension_attempts(person) WHERE stage IN ('prepare','gate_reserved','transition');
CREATE TABLE ascension_receipts(
    id INTEGER PRIMARY KEY,
    attempt INTEGER NOT NULL UNIQUE REFERENCES ascension_attempts(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('ascended','repelled','aborted')),
    receipt_digest TEXT NOT NULL UNIQUE,
    detail TEXT NOT NULL
);
CREATE INDEX aa_by_stage ON ascension_attempts(stage,updated_year DESC);
"""


@dataclass(frozen=True)
class AscensionOutcome:
    """Compact summary of a terminal ascension transition."""
    outcome: str
    digest: str


def _digest(attempt_id, person_id, year, outcome):
    return hashlib.sha256(
        json.dumps(
            {'a': attempt_id, 'p': person_id, 'y': year, 'o': outcome},
            sort_keys=True,
            separators=(',', ':'),
        ).encode('utf-8')
    ).hexdigest()[:24]


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _open_attempts(db, year, seed):
    candidates = db.execute(
        '''SELECT p.id,p.home,p.realm,p.comprehension FROM people p
           WHERE p.death IS NULL AND p.realm>=6
             AND NOT EXISTS (
                 SELECT 1 FROM ascension_attempts aa
                 WHERE aa.person=p.id AND aa.stage IN ('prepare','gate_reserved','transition')
             )
           ORDER BY p.realm DESC,p.comprehension DESC,p.id LIMIT 6'''
    ).fetchall()
    has_karma = _has_table(db, 'karma_accounts')
    for pid, site_id, realm, comp in candidates:
        rng = rng_for(seed, 'ascend-open', pid, year)
        if rng.randrange(100) >= 15:
            continue
        karma_mod = 0
        if has_karma:
            krow = db.execute(
                'SELECT net_karma FROM karma_accounts WHERE person=?', (pid,)
            ).fetchone()
            if krow and krow[0] is not None:
                karma_mod = max(-15, min(15, krow[0] // 10))
        readiness = max(0, min(100, 40 + (comp // 2) + (realm - 6) * 8 + karma_mod))
        db.execute(
            '''INSERT OR IGNORE INTO ascension_attempts
               (person,settlement,started_year,updated_year,stage,readiness_score,estate_settled)
               VALUES(?,?,?,?,'prepare',?,0)''',
            (pid, site_id, year, year, readiness),
        )


def _advance_attempts(db, year, seed):
    rows = db.execute(
        '''SELECT aa.id,aa.person,aa.stage,aa.readiness_score,p.death
           FROM ascension_attempts aa
           JOIN people p ON p.id=aa.person
           WHERE aa.stage IN ('prepare','gate_reserved','transition')
           ORDER BY aa.id LIMIT 16'''
    ).fetchall()
    for aid, pid, stage, ready, death in rows:
        if death is not None:
            outcome = 'aborted'
            dg = _digest(aid, pid, year, outcome)
            db.execute(
                "UPDATE ascension_attempts SET stage='aborted',updated_year=?,estate_settled=1 WHERE id=?",
                (year, aid),
            )
            db.execute(
                '''INSERT OR IGNORE INTO ascension_receipts(attempt,person,year,outcome,receipt_digest,detail)
                   VALUES(?,?,?,?,?,'Candidate passed away prior to gate transition.')''',
                (aid, pid, year, outcome, dg),
            )
            continue
        if stage == 'prepare':
            db.execute(
                "UPDATE ascension_attempts SET stage='gate_reserved',updated_year=? WHERE id=?",
                (year, aid),
            )
        elif stage == 'gate_reserved':
            db.execute(
                "UPDATE ascension_attempts SET stage='transition',updated_year=? WHERE id=?",
                (year, aid),
            )
        else:
            rng = rng_for(seed, 'ascend-resolve', aid, year)
            roll = rng.randrange(100)
            outcome = 'ascended' if roll < max(20, min(88, ready)) else 'repelled'
            dg = _digest(aid, pid, year, outcome)
            db.execute(
                'UPDATE ascension_attempts SET stage=?,updated_year=?,estate_settled=1 WHERE id=?',
                (outcome, year, aid),
            )
            detail = 'Passed ascension boundary gate.' if outcome == 'ascended' else 'Repelled at boundary; mortal records preserved.'
            db.execute(
                '''INSERT OR IGNORE INTO ascension_receipts(attempt,person,year,outcome,receipt_digest,detail)
                   VALUES(?,?,?,?,?,?)''',
                (aid, pid, year, outcome, dg, detail),
            )


def step(world, year):
    if not rules.get(world.db, 'ascension-gates-enabled'):
        return
    _advance_attempts(world.db, year, world.seed)
    _open_attempts(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active and completed ascension gate attempts and receipts."""
    for aid, pid, site_id, sy, uy, stage, ready, settled in page_rows(
        db,
        '''SELECT id,person,settlement,started_year,updated_year,stage,readiness_score,estate_settled
           FROM ascension_attempts ORDER BY stage IN ('prepare','gate_reserved','transition') DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Ascension #{aid} | person #{pid} (site #{site_id}) yr {sy}-{uy} | '
            f'ready {ready} | estate {settled} | {stage}'
        )
