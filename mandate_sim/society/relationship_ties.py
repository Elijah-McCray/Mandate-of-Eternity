"""Directed pairwise social ties tracking trust, respect, rivalry, and obligation.

Implements Sections 028, 061, and 074 of the Mandate of Eternity specification:
- Models asymmetric directed relationships (`social_ties`) so person A's trust
  or obligation toward person B can differ from B's view of A.
- Updates familiarity, trust, respect, rivalry, and obligation deterministically
  from shared residence, rank gaps, and recorded social events.
- Feeds `decision_engine.py` so strong obligations nudge individuals toward
  household care or institutional service.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE social_ties(
    actor INTEGER NOT NULL REFERENCES people(id),
    target INTEGER NOT NULL REFERENCES people(id),
    familiarity INTEGER NOT NULL DEFAULT 10 CHECK(familiarity BETWEEN 0 AND 100),
    trust INTEGER NOT NULL DEFAULT 50 CHECK(trust BETWEEN 0 AND 100),
    respect INTEGER NOT NULL DEFAULT 50 CHECK(respect BETWEEN 0 AND 100),
    rivalry INTEGER NOT NULL DEFAULT 0 CHECK(rivalry BETWEEN 0 AND 100),
    obligation INTEGER NOT NULL DEFAULT 0 CHECK(obligation BETWEEN 0 AND 100),
    updated_year INTEGER NOT NULL,
    PRIMARY KEY(actor,target),
    CHECK(actor<>target)
);
CREATE INDEX st_by_actor_obl ON social_ties(actor,obligation DESC,trust DESC);
CREATE INDEX st_by_actor_riv ON social_ties(actor,rivalry DESC);
"""


@dataclass(frozen=True)
class TieSummary:
    """Compact summary of an individual's strongest obligations and rivalries."""
    max_obligation: int
    max_rivalry: int


def _step_ties(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        residents = db.execute(
            '''SELECT id,realm FROM people
               WHERE home=? AND death IS NULL
               ORDER BY realm DESC,id LIMIT 8''',
            (site_id,),
        ).fetchall()
        if len(residents) < 2:
            continue
        for i in range(len(residents) - 1):
            a_id, a_realm = residents[i]
            b_id, b_realm = residents[i + 1]
            if a_id == b_id:
                continue
            rng = rng_for(seed, 'social-tie', a_id, b_id, year)
            if rng.randrange(100) >= 35:
                continue
            row = db.execute(
                '''SELECT familiarity,trust,respect,rivalry,obligation
                   FROM social_ties WHERE actor=? AND target=?''',
                (a_id, b_id),
            ).fetchone()
            fam, trust, resp, riv, obl = row if row else (12, 50, 50, 0, 0)
            fam = min(100, fam + 4)
            roll = rng.randrange(100)
            if roll < 45:
                trust = min(100, trust + 3)
                obl = min(100, obl + 2)
                riv = max(0, riv - 1)
            elif roll < 75:
                resp = min(100, resp + (3 if b_realm >= a_realm else 1))
            else:
                riv = min(100, riv + 5)
                trust = max(0, trust - 3)
            db.execute(
                '''INSERT INTO social_ties(actor,target,familiarity,trust,respect,rivalry,obligation,updated_year)
                   VALUES(?,?,?,?,?,?,?,?)
                   ON CONFLICT(actor,target) DO UPDATE SET
                     familiarity=excluded.familiarity,
                     trust=excluded.trust,
                     respect=excluded.respect,
                     rivalry=excluded.rivalry,
                     obligation=excluded.obligation,
                     updated_year=excluded.updated_year''',
                (a_id, b_id, fam, trust, resp, riv, obl, year),
            )


def step(world, year):
    if not rules.get(world.db, 'relationship-ties-enabled'):
        return
    _step_ties(world.db, year, world.seed)


def inspect(db, page=1):
    """Display directed social ties ordered by obligation and rivalry."""
    for actor, target, fam, trust, resp, riv, obl, yr in page_rows(
        db,
        '''SELECT actor,target,familiarity,trust,respect,rivalry,obligation,updated_year
           FROM social_ties ORDER BY obligation DESC,rivalry DESC,actor,target''',
        (),
        page,
    ):
        print(
            f'Tie #{actor}->#{target} | fam {fam} trust {trust} resp {resp} '
            f'riv {riv} obl {obl} (yr {yr})'
        )
