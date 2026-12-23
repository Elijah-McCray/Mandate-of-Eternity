"""Structured non-privileged fictional and spiritual encounter resolver.

Implements Sections 18 and 51 of the Mandate of Eternity specification:
- Resolves domain-grounded encounters (`sparring_exchange`, `omen_sighting`,
  `wild_beast_clash`, `scholar_debate`, `relic_inspection`) using real
  participant state (`realm`, `aptitude_profiles`, `anatomy_plans`,
  `tracked_artifacts`, `cognitive_profiles`).
- Records itemized resolution factors so outcomes are explainable rather than
  arbitrary lore drops.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE resolved_encounters(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('sparring_exchange','omen_sighting','wild_beast_clash','scholar_debate','relic_inspection')),
    actor_a INTEGER NOT NULL REFERENCES people(id),
    actor_b INTEGER REFERENCES people(id),
    score_a INTEGER NOT NULL,
    score_b INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('actor_a_edge','actor_b_edge','draw','mutual_insight','withdrew'))
);
CREATE TABLE encounter_factors(
    id INTEGER PRIMARY KEY,
    encounter INTEGER NOT NULL REFERENCES resolved_encounters(id),
    side TEXT NOT NULL CHECK(side IN ('a','b','site')),
    factor_code TEXT NOT NULL,
    delta INTEGER NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX res_enc_by_site ON resolved_encounters(settlement,year DESC,id DESC);
CREATE INDEX enc_factors_by_enc ON encounter_factors(encounter,side);
"""

KINDS = ('sparring_exchange', 'omen_sighting', 'wild_beast_clash', 'scholar_debate', 'relic_inspection')


@dataclass(frozen=True)
class EncFactor:
    side: str
    code: str
    delta: int
    detail: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _score_actor(db, person, side, kind, realm):
    factors = [EncFactor(side, 'REALM_BASE', realm * 14 + 20, f'Cultivation realm {realm}.')]
    if _has_table(db, 'aptitude_profiles'):
        row = db.execute(
            'SELECT comprehension,expression,stage FROM aptitude_profiles WHERE person=?',
            (person,),
        ).fetchone()
        if row:
            bonus = (row[0] // 10) if kind == 'scholar_debate' else (row[1] // 12)
            factors.append(EncFactor(side, 'APTITUDE', bonus, f'{row[2]} aptitude ({row[1]}%).'))
    if _has_table(db, 'anatomy_plans') and kind in ('sparring_exchange', 'wild_beast_clash'):
        row = db.execute(
            'SELECT flow_capacity,status FROM anatomy_plans WHERE person=?', (person,)
        ).fetchone()
        if row:
            bonus = -6 if row[1] == 'fractured' else (row[0] // 12)
            factors.append(EncFactor(side, 'ANATOMY', bonus, f'Body plan {row[1]} (cap {row[0]}%).'))
    if _has_table(db, 'tracked_artifacts'):
        row = db.execute(
            "SELECT max(grade) FROM tracked_artifacts WHERE holder_person=? AND status IN ('intact','relic')",
            (person,),
        ).fetchone()
        if row and row[0] is not None:
            factors.append(EncFactor(side, 'ARTIFACT', row[0] // 10, f'Carried artifact Q{row[0]}.'))
    if _has_table(db, 'cognitive_profiles'):
        row = db.execute(
            'SELECT clarity,fatigue FROM cognitive_profiles WHERE person=?', (person,)
        ).fetchone()
        if row:
            bonus = (row[0] - row[1]) // 12
            factors.append(EncFactor(side, 'MIND_STATE', bonus, f'Clarity {row[0]}%, fatigue {row[1]}%.'))
    return sum(f.delta for f in factors), factors


def step_encounters(db, year, seed):
    """Resolve deterministic local encounters among living residents."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'res-enc', site, year)
        if rng.randrange(100) >= 34:
            continue
        actors = db.execute(
            '''SELECT id,realm FROM people
               WHERE home=? AND death IS NULL ORDER BY realm DESC,id LIMIT 6''',
            (site,),
        ).fetchall()
        if not actors:
            continue
        a_id, a_realm = actors[rng.randrange(len(actors))]
        kind = KINDS[rng.randrange(len(KINDS))]
        b_id, b_realm = (None, 0)
        if len(actors) >= 2 and kind in ('sparring_exchange', 'scholar_debate'):
            other = actors[(rng.randrange(len(actors) - 1) + 1) % len(actors)]
            if other[0] != a_id:
                b_id, b_realm = other

        score_a, fac_a = _score_actor(db, a_id, 'a', kind, a_realm)
        score_a += rng.randint(-4, 6)
        fac_b = []
        if b_id is not None:
            score_b, fac_b = _score_actor(db, b_id, 'b', kind, b_realm)
            score_b += rng.randint(-4, 6)
        else:
            score_b = 26 + rng.randrange(22)
            fac_b.append(EncFactor('site', 'ENV_THRESHOLD', score_b, f'Local {kind} challenge threshold.'))

        diff = score_a - score_b
        if kind in ('scholar_debate', 'omen_sighting') and abs(diff) <= 6:
            outcome = 'mutual_insight'
        elif diff >= 8:
            outcome = 'actor_a_edge'
        elif diff <= -8:
            outcome = 'actor_b_edge'
        elif score_a < 28:
            outcome = 'withdrew'
        else:
            outcome = 'draw'

        cur = db.execute(
            '''INSERT INTO resolved_encounters
               (settlement,year,kind,actor_a,actor_b,score_a,score_b,outcome)
               VALUES(?,?,?,?,?,?,?,?)''',
            (site, year, kind, a_id, b_id, score_a, score_b, outcome),
        )
        eid = cur.lastrowid
        for fac in fac_a + fac_b:
            db.execute(
                '''INSERT INTO encounter_factors(encounter,side,factor_code,delta,detail)
                   VALUES(?,?,?,?,?)''',
                (eid, fac.side, fac.code, fac.delta, fac.detail),
            )
        if outcome == 'mutual_insight':
            db.execute('UPDATE people SET progress=progress+1 WHERE id=? AND realm<10', (a_id,))
            if b_id is not None:
                db.execute('UPDATE people SET progress=progress+1 WHERE id=? AND realm<10', (b_id,))


def step(world, year):
    if not rules.get(world.db, 'encounter-resolution-enabled'):
        return
    step_encounters(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for eid, site, yr, kind, a_id, b_id, sa, sb, out in page_rows(
        db,
        '''SELECT id,settlement,year,kind,actor_a,actor_b,score_a,score_b,outcome
           FROM resolved_encounters ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Enc #{eid} site #{site} yr {yr} {kind} [{out}] '
            f'| #{a_id}({sa}) vs #{b_id or "env"}({sb})'
        )
