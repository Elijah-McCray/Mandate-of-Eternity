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
CREATE TABLE relationship_impressions(
    actor INTEGER NOT NULL REFERENCES people(id),
    target INTEGER NOT NULL REFERENCES people(id),
    affection INTEGER NOT NULL DEFAULT 50 CHECK(affection BETWEEN 0 AND 100),
    grievance INTEGER NOT NULL DEFAULT 0 CHECK(grievance BETWEEN 0 AND 100),
    fear INTEGER NOT NULL DEFAULT 0 CHECK(fear BETWEEN 0 AND 100),
    loyalty INTEGER NOT NULL DEFAULT 0 CHECK(loyalty BETWEEN 0 AND 100),
    ideological_agreement INTEGER NOT NULL DEFAULT 50 CHECK(ideological_agreement BETWEEN 0 AND 100),
    perceived_reliability INTEGER NOT NULL DEFAULT 50 CHECK(perceived_reliability BETWEEN 0 AND 100),
    evidence_count INTEGER NOT NULL DEFAULT 0 CHECK(evidence_count>=0),
    updated_year INTEGER NOT NULL,
    PRIMARY KEY(actor,target), CHECK(actor<>target)
);
CREATE INDEX ri_by_actor_loyalty ON relationship_impressions(actor,loyalty DESC,affection DESC);
CREATE INDEX ri_by_actor_grievance ON relationship_impressions(actor,grievance DESC,fear DESC);
"""


@dataclass(frozen=True)
class TieSummary:
    """Compact summary of an individual's strongest obligations and rivalries."""
    max_obligation: int
    max_rivalry: int


def _has_table(db, name):
    return bool(db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone())


def _step_ties(db, year, seed):
    # Recorded family ties establish familiarity but do not imply identical
    # feelings.  The directional scores remain separate and may later diverge.
    if _has_table(db, 'kinship_links'):
        kin_rows = db.execute(
            '''SELECT k.first_person,k.second_person,k.relation,k.degree
               FROM kinship_links k JOIN people a ON a.id=k.first_person
               JOIN people b ON b.id=k.second_person
               WHERE a.death IS NULL AND b.death IS NULL
                 AND k.relation IN ('parent','child','sibling','grandparent','grandchild')
               ORDER BY k.first_person,k.second_person'''
        ).fetchall()
        for actor, target, relation, degree in kin_rows:
            base_trust = 68 if degree == 1 else 60
            base_obligation = 30 if degree == 1 else 16
            db.execute(
                '''INSERT OR IGNORE INTO social_ties
                   (actor,target,familiarity,trust,respect,rivalry,obligation,updated_year)
                   VALUES(?,?,100,?,?,0,?,?)''',
                (actor, target, base_trust, 50, base_obligation, year),
            )

    # Concrete social events alter ties before ambient local interactions.
    if _has_table(db, 'events'):
        recent = db.execute(
            '''SELECT person,kind,detail FROM events WHERE year=? AND person IS NOT NULL
               AND kind IN ('inheritance','household_succession','household_moved','betrayal','oath_fulfilled')
               ORDER BY id''', (year,)
        ).fetchall()
        for actor, kind, detail in recent:
            targets = db.execute(
                '''SELECT target FROM social_ties WHERE actor=? ORDER BY obligation DESC,familiarity DESC,target LIMIT 3''',
                (actor,),
            ).fetchall()
            for (target,) in targets:
                if kind in ('inheritance', 'household_succession', 'oath_fulfilled'):
                    db.execute('''UPDATE social_ties SET trust=min(100,trust+4),
                                  obligation=min(100,obligation+3),updated_year=?
                                  WHERE actor=? AND target=?''', (year, actor, target))
                elif kind == 'betrayal':
                    db.execute('''UPDATE social_ties SET trust=max(0,trust-12),
                                  rivalry=min(100,rivalry+12),updated_year=?
                                  WHERE actor=? AND target=?''', (year, actor, target))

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

    # Impressions deliberately remain a separate, sparse subjective layer.  A
    # recorded event is evidence about a relationship, not proof that either
    # participant shares the other's feeling or political belief.
    ties = db.execute(
        '''SELECT actor,target,trust,respect,rivalry,obligation
           FROM social_ties ORDER BY actor,target'''
    ).fetchall()
    for actor, target, trust, respect, rivalry, obligation in ties:
        prior = db.execute(
            '''SELECT affection,grievance,fear,loyalty,ideological_agreement,
                      perceived_reliability,evidence_count
               FROM relationship_impressions WHERE actor=? AND target=?''',
            (actor, target),
        ).fetchone()
        if prior:
            affection, grievance, fear, loyalty, agreement, reliability, evidence = prior
        else:
            affection = max(5, min(95, 35 + trust // 3 - rivalry // 5))
            grievance, fear = max(0, rivalry // 3), 0
            loyalty = min(90, obligation // 2)
            agreement, reliability, evidence = 50, trust, 0
        # Scores evolve toward observable interaction outcomes slowly; this
        # avoids annual random rewrites and retains persistent disagreement.
        affection = max(0, min(100, affection + (trust - 50) // 12 - rivalry // 20))
        grievance = max(0, min(100, grievance + (rivalry - 25) // 12 - trust // 35))
        fear = max(0, min(100, fear + (rivalry - respect) // 18))
        loyalty = max(0, min(100, loyalty + (obligation - 30) // 10 + (trust - 50) // 20))
        reliability = max(0, min(100, reliability + (trust - reliability) // 4 - rivalry // 30))
        # Ideological agreement is intentionally noisy and private; rank and
        # co-residence never become an automatic shared doctrine.
        rng = rng_for(seed, 'relationship-impression', actor, target, year)
        if rng.randrange(100) < min(30, 5 + evidence):
            agreement = max(0, min(100, agreement + (1 if trust >= rivalry else -1) * (1 + rng.randrange(3))))
        db.execute(
            '''INSERT INTO relationship_impressions
               (actor,target,affection,grievance,fear,loyalty,ideological_agreement,
                perceived_reliability,evidence_count,updated_year)
               VALUES(?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(actor,target) DO UPDATE SET
                 affection=excluded.affection,grievance=excluded.grievance,
                 fear=excluded.fear,loyalty=excluded.loyalty,
                 ideological_agreement=excluded.ideological_agreement,
                 perceived_reliability=excluded.perceived_reliability,
                 evidence_count=excluded.evidence_count,updated_year=excluded.updated_year''',
            (actor, target, affection, grievance, fear, loyalty, agreement,
             reliability, evidence + 1, year),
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


def inspect_impressions(db, actor, page=1):
    """Show one person's dated, subjective impressions without treating them as fact."""
    for target, affection, grievance, fear, loyalty, agreement, reliability, evidence, yr in page_rows(
        db,
        '''SELECT target,affection,grievance,fear,loyalty,ideological_agreement,
                  perceived_reliability,evidence_count,updated_year
           FROM relationship_impressions WHERE actor=?
           ORDER BY loyalty DESC,grievance DESC,target''',
        (actor,), page,
    ):
        print(f'Impression #{actor}->#{target} | affection {affection} grievance {grievance} '
              f'fear {fear} loyalty {loyalty} agreement {agreement} reliability {reliability} '
              f'evidence {evidence} (yr {yr})')
