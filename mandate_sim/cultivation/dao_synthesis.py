"""Personal Dao concept mastery graph, principle synthesis, and alias deduplication.

Implements Sections 014, 046, and 087 of the Mandate of Eternity specification:
- Tracks per-person depth across distinct conceptual principle families
  (`awareness` -> `understanding` -> `application` -> `insight` -> `mastery` -> `integration`).
- Allows synthesis of compatible principle pairs only when the researcher holds
  sufficient mastery of both antecedents; records canonical SHA-256 digests so
  independent convergent discoveries share an equivalent alias without merging
  their personal histories.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE dao_principle_mastery(
    person INTEGER NOT NULL REFERENCES people(id),
    principle TEXT NOT NULL CHECK(principle IN (
        'wood','fire','earth','metal','water','yin','yang','flow','stillness','cycle'
    )),
    depth_score INTEGER NOT NULL DEFAULT 10 CHECK(depth_score BETWEEN 0 AND 100),
    stage TEXT NOT NULL CHECK(stage IN (
        'awareness','understanding','application','insight','mastery','integration'
    )),
    updated_year INTEGER NOT NULL,
    PRIMARY KEY(person,principle)
);
CREATE TABLE dao_synthesis_works(
    id INTEGER PRIMARY KEY,
    author INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    created_year INTEGER NOT NULL,
    first_principle TEXT NOT NULL,
    second_principle TEXT NOT NULL,
    coherence INTEGER NOT NULL CHECK(coherence BETWEEN 0 AND 100),
    local_modifier_cap INTEGER NOT NULL CHECK(local_modifier_cap BETWEEN 1 AND 15),
    canonical_digest TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('draft','verified','rejected')),
    CHECK(first_principle<>second_principle)
);
CREATE INDEX dao_pm_by_stage ON dao_principle_mastery(stage,depth_score DESC);
CREATE INDEX dao_syn_by_digest ON dao_synthesis_works(canonical_digest,created_year);
CREATE INDEX dao_syn_by_author ON dao_synthesis_works(author,created_year DESC);
"""

PRINCIPLES = ('wood', 'fire', 'earth', 'metal', 'water', 'yin', 'yang', 'flow', 'stillness', 'cycle')

COMPATIBLE_PAIRS = {
    frozenset(('water', 'flow')): 14,
    frozenset(('earth', 'stillness')): 13,
    frozenset(('yin', 'yang')): 16,
    frozenset(('wood', 'cycle')): 12,
    frozenset(('fire', 'yang')): 11,
    frozenset(('metal', 'stillness')): 10,
    frozenset(('water', 'yin')): 11,
}


@dataclass(frozen=True)
class SynthesisEval:
    """Deterministic compatibility evaluation of two antecedent principles."""
    coherence: int
    cap: int
    status: str
    digest: str


def _stage_for(depth):
    if depth >= 88:
        return 'integration'
    if depth >= 72:
        return 'mastery'
    if depth >= 56:
        return 'insight'
    if depth >= 40:
        return 'application'
    if depth >= 22:
        return 'understanding'
    return 'awareness'


def _canonical_digest(p1, p2):
    ordered = sorted((p1, p2))
    return hashlib.sha256(
        json.dumps({'pair': ordered, 'v': 1}, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:20]


def _advance_mastery(db, year, seed):
    """Advance conceptual principle depth for active cultivators."""
    people = db.execute(
        '''SELECT id,realm,comprehension FROM people
           WHERE death IS NULL AND realm>=2
           ORDER BY realm DESC,comprehension DESC,id LIMIT 20'''
    ).fetchall()
    for pid, realm, comp in people:
        rng = rng_for(seed, 'dao-mastery', pid, year)
        p = PRINCIPLES[rng.randrange(len(PRINCIPLES))]
        gain = max(2, 3 + (comp - 40) // 12 + rng.randrange(4))
        existing = db.execute(
            'SELECT depth_score FROM dao_principle_mastery WHERE person=? AND principle=?',
            (pid, p),
        ).fetchone()
        new_depth = min(100, (existing[0] if existing else 8) + gain)
        stage = _stage_for(new_depth)
        db.execute(
            '''INSERT INTO dao_principle_mastery(person,principle,depth_score,stage,updated_year)
               VALUES(?,?,?,?,?)
               ON CONFLICT(person,principle) DO UPDATE SET
                 depth_score=excluded.depth_score,
                 stage=excluded.stage,
                 updated_year=excluded.updated_year''',
            (pid, p, new_depth, stage, year),
        )


def _evaluate_pair(p1, d1, p2, d2):
    pair = frozenset((p1, p2))
    bonus = COMPATIBLE_PAIRS.get(pair, -4)
    coherence = max(0, min(100, ((d1 + d2) // 2) + bonus))
    cap = max(1, min(15, 3 + coherence // 10))
    status = 'verified' if coherence >= 62 else 'draft' if coherence >= 42 else 'rejected'
    return SynthesisEval(
        coherence=coherence,
        cap=cap,
        status=status,
        digest=_canonical_digest(p1, p2),
    )


def _attempt_syntheses(db, year, seed):
    """Attempt principle synthesis for practitioners mastering at least two principles."""
    authors = db.execute(
        '''SELECT d.person,p.home FROM dao_principle_mastery d
           JOIN people p ON p.id=d.person
           WHERE p.death IS NULL AND d.depth_score>=40
           GROUP BY d.person HAVING count(*)>=2
           ORDER BY d.person LIMIT 12'''
    ).fetchall()
    for pid, site in authors:
        rng = rng_for(seed, 'dao-synth', pid, year)
        if rng.randrange(100) >= 30:
            continue
        top = db.execute(
            '''SELECT principle,depth_score FROM dao_principle_mastery
               WHERE person=? ORDER BY depth_score DESC,principle LIMIT 2''',
            (pid,),
        ).fetchall()
        if len(top) < 2:
            continue
        (p1, d1), (p2, d2) = sorted(top, key=lambda r: r[0])
        already = db.execute(
            '''SELECT 1 FROM dao_synthesis_works
               WHERE author=? AND first_principle=? AND second_principle=? LIMIT 1''',
            (pid, p1, p2),
        ).fetchone()
        if already:
            continue
        ev = _evaluate_pair(p1, d1, p2, d2)
        db.execute(
            '''INSERT INTO dao_synthesis_works
               (author,settlement,created_year,first_principle,second_principle,
                coherence,local_modifier_cap,canonical_digest,status)
               VALUES(?,?,?,?,?,?,?,?,?)''',
            (pid, site, year, p1, p2, ev.coherence, ev.cap, ev.digest, ev.status),
        )


def step_synthesis(db, year, seed):
    """Advance conceptual Dao mastery and evaluate compatible principle syntheses."""
    _advance_mastery(db, year, seed)
    _attempt_syntheses(db, year, seed)


def step(world, year):
    if not rules.get(world.db, 'dao-synthesis-enabled'):
        return
    step_synthesis(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recent personal Dao principle synthesis works."""
    for sid, auth, site, yr, p1, p2, coh, cap, digest, status in page_rows(
        db,
        '''SELECT id,author,settlement,created_year,first_principle,second_principle,
                  coherence,local_modifier_cap,canonical_digest,status
           FROM dao_synthesis_works ORDER BY created_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Synthesis #{sid} | p#{auth} site #{site} yr {yr} | {p1}+{p2} | '
            f'coh={coh}% cap=+{cap}% | {digest[:8]} | {status}'
        )
