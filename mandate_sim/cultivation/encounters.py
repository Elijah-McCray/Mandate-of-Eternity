"""Abstract spiritual encounters, technique interactions and witness records."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record
from mandate_sim.world import rules, spiritual_laws

SCHEMA = """
CREATE TABLE spiritual_encounters(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN (
        'formal_duel','ward_contest','rivalry_clash','perception_test','territorial_dispute'
    )),
    initiator INTEGER NOT NULL REFERENCES people(id),
    respondent INTEGER NOT NULL REFERENCES people(id),
    initiator_technique INTEGER REFERENCES techniques(id),
    respondent_technique INTEGER REFERENCES techniques(id),
    objective TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN (
        'initiator_prevailed','respondent_prevailed','draw','withdrawn','negotiated'
    )),
    initiator_cost INTEGER NOT NULL CHECK(initiator_cost>=0),
    respondent_cost INTEGER NOT NULL CHECK(respondent_cost>=0),
    initiator_strain INTEGER NOT NULL CHECK(initiator_strain>=0),
    respondent_strain INTEGER NOT NULL CHECK(respondent_strain>=0),
    event INTEGER REFERENCES events(id),
    CHECK(initiator<>respondent)
);
CREATE INDEX encounters_by_site ON spiritual_encounters(site,year DESC,id DESC);
CREATE INDEX encounters_by_initiator ON spiritual_encounters(initiator,year DESC,id DESC);
CREATE INDEX encounters_by_respondent ON spiritual_encounters(respondent,year DESC,id DESC);
CREATE TABLE encounter_witnesses(
    encounter INTEGER NOT NULL REFERENCES spiritual_encounters(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    perceived_winner INTEGER REFERENCES people(id),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 10 AND 100),
    PRIMARY KEY(encounter,person)
);
"""

ROOT_NAMES = ('None', 'Metal', 'Wood', 'Water', 'Fire',
              'Earth', 'Lightning', 'Ice', 'Wind', 'Space')
KINDS = ('formal_duel', 'ward_contest', 'rivalry_clash', 'perception_test', 'territorial_dispute')


def _best_technique(db, pid):
    """Best technique.

    Parameters: db, pid.
    """
    row = db.execute(
        '''SELECT
            k.technique,
            k.mastery,
            t.power,
            t.affinity
        FROM knowledge k
        JOIN techniques t ON t.id=k.technique
        WHERE k.person=? ORDER BY k.mastery DESC,t.power DESC,k.technique LIMIT 1''',
        (pid,),
    ).fetchone()
    return row if row else (None, 0, 0, 0)


def _combat_score(db, pid, realm, strength, comp, tech_row, opp_affinity):
    """Combat score.

    Parameters: db, pid, realm, strength, comp, tech_row, opp_affinity.
    """
    tid, mastery, power, aff = tech_row
    base = realm * 22 + strength // 3 + comp // 4 + mastery // 2 + power // 3
    if aff and opp_affinity and 0 < aff < len(ROOT_NAMES) and 0 < opp_affinity < len(ROOT_NAMES):
        s, _, _ = spiritual_laws.resonance_modifier(db, ROOT_NAMES[aff], ROOT_NAMES[opp_affinity])
        base += s // 2
    if tid is not None:
        from mandate_sim.cultivation import personal_styles
        profile = personal_styles.encounter_profile(db, pid, tid)
        if profile:
            _sid, specialization, contribution, _relief = profile
            base += contribution if specialization in ('precision', 'flow', 'comprehension') else contribution // 2
    return max(1, base)


def _style_costs(db, person, technique, energy_cost, strain_cost):
    """Apply an active style's bounded conservation/resilience benefit."""
    if technique is None:
        return energy_cost, strain_cost
    from mandate_sim.cultivation import personal_styles
    profile = personal_styles.encounter_profile(db, person, technique)
    if not profile:
        return energy_cost, strain_cost
    _sid, specialization, contribution, relief = profile
    reduction = relief + (max(0, contribution // 2) if specialization == 'conservation' else 0)
    energy_cost = max(1, energy_cost - reduction)
    if specialization in ('resilience', 'conservation'):
        strain_cost = max(0, strain_cost - max(1, relief))
    return energy_cost, strain_cost


def step(w, year):
    """Step.

    Parameters: w, year.
    """
    db = w.db
    if not rules.get(db, 'encounters-enabled'):
        return
    seed = int(w.meta('seed'))
    # Pick bounded set of settlements with active cultivators to evaluate abstract contests
    sites = db.execute(
        '''SELECT home FROM people WHERE death IS NULL AND realm>=1 AND home IS NOT NULL
        GROUP BY home HAVING count(*)>=2 ORDER BY home LIMIT 12'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'encounter-site', site, year)
        if rng.randrange(100) >= 28:
            continue
        fighters = db.execute(
            '''SELECT
                p.id,
                p.realm,
                p.strength,
                p.comprehension,
                p.ambition,
                p.loyalty
            FROM people p WHERE p.death IS NULL AND p.home=? AND p.realm>=1
            AND NOT EXISTS (SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
            ORDER BY p.ambition DESC,p.id LIMIT 10''',
            (site,),
        ).fetchall()
        if len(fighters) < 2:
            continue
        a = fighters[rng.randrange(len(fighters))]
        b_pool = [f for f in fighters if f[0] != a[0] and abs(f[1] - a[1]) <= 1]
        if not b_pool:
            continue
        b = b_pool[rng.randrange(len(b_pool))]
        aid, arealm, astr, acomp, aamb, aloy = a
        bid, brealm, bstr, bcomp, bamb, bloy = b
        kind = KINDS[rng.randrange(len(KINDS))]
        atech = _best_technique(db, aid)
        btech = _best_technique(db, bid)
        ascore = _combat_score(db, aid, arealm, astr, acomp, atech,
                               btech[3]) + rng.randrange(-10, 11)
        bscore = _combat_score(db, bid, brealm, bstr, bcomp, btech,
                               atech[3]) + rng.randrange(-10, 11)

        # Peaceful withdrawal or negotiated settlement are legitimate outcomes
        if aloy + bloy > 145 and rng.randrange(100) < 30:
            outcome = 'negotiated'
            acost, bcost, astrain, bstrain = 2, 2, 0, 0
        elif abs(ascore - bscore) > 35 and rng.randrange(100) < 40:
            outcome = 'withdrawn'
            acost, bcost, astrain, bstrain = 4, 4, 1, 1
        elif abs(ascore - bscore) <= 6:
            outcome = 'draw'
            acost, bcost, astrain, bstrain = 8, 8, 2, 2
        elif ascore > bscore:
            outcome = 'initiator_prevailed'
            acost, bcost, astrain, bstrain = 7, 10, 1, 4
        else:
            outcome = 'respondent_prevailed'
            acost, bcost, astrain, bstrain = 10, 7, 4, 1

        acost, astrain = _style_costs(db, aid, atech[0], acost, astrain)
        bcost, bstrain = _style_costs(db, bid, btech[0], bcost, bstrain)

        # Deduct finite practice progress as abstract energy expenditure without going negative
        db.execute('UPDATE people SET progress=max(0,progress-?) WHERE id=?', (acost, aid))
        db.execute('UPDATE people SET progress=max(0,progress-?) WHERE id=?', (bcost, bid))

        objective = f'{kind.replace("_", " ")} at settlement #{site}'
        ev = record(
            db, year, 'spiritual_encounter', aid,
            f'{kind} with person #{bid} at settlement #{site}: {outcome}',
        )
        enc_id = db.execute(
            '''INSERT INTO spiritual_encounters
            (site,year,kind,initiator,respondent,initiator_technique,respondent_technique,
             objective,outcome,initiator_cost,respondent_cost,initiator_strain,respondent_strain,event)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (site, year, kind, aid, bid, atech[0], btech[0], objective, outcome,
             acost, bcost, astrain, bstrain, ev),
        ).lastrowid

        # Encounter rows are immutable; intellectual consequences live on the
        # existing lineage adaptation history instead.
        from mandate_sim.cultivation import personal_styles
        personal_styles.record_encounter_adaptation(db, year, aid, atech[0], outcome, 'initiator')
        personal_styles.record_encounter_adaptation(db, year, bid, btech[0], outcome, 'respondent')

        # Record bounded witness impressions (uncertain observation, not true stats)
        witnesses = db.execute(
            '''SELECT
                id,
                comprehension
            FROM people WHERE death IS NULL AND home=?
            AND id NOT IN (?,?) ORDER BY id LIMIT 4''',
            (site, aid, bid),
        ).fetchall()
        true_winner = aid if outcome == 'initiator_prevailed' else (
            bid if outcome == 'respondent_prevailed' else None)
        for wid, wcomp in witnesses:
            wrng = rng_for(seed, 'encounter-witness', wid, enc_id)
            conf = max(15, min(95, 35 + wcomp // 2 + wrng.randrange(-10, 11)))
            perceived = true_winner
            if true_winner is not None and conf < 45 and wrng.randrange(100) < 25:
                perceived = None
            db.execute(
                'INSERT OR IGNORE INTO encounter_witnesses VALUES(?,?,?,?,?)',
                (enc_id, wid, year, perceived, conf),
            )
            if perceived is not None and db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='personal_evidence'"
            ).fetchone():
                from mandate_sim.society import beliefs
                beliefs.observe(db, year, wid, perceived, 'prowess', ev,
                                45 if outcome == 'negotiated' else 60, conf, 'direct')

        # Propagate social bond consequence from the encounter outcome
        first_p, second_p = (aid, bid) if aid < bid else (bid, aid)
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='social_bonds'").fetchone():
            existing_bond = db.execute(
                'SELECT kind FROM social_bonds WHERE first=? AND second=?',
                (first_p, second_p),
            ).fetchone()
            new_kind = None
            bond_reason = None
            if outcome in ('initiator_prevailed', 'respondent_prevailed') and kind in (
                'rivalry_clash', 'territorial_dispute',
            ):
                if not existing_bond:
                    new_kind = 'rivals'
                    bond_reason = f'{kind} #{enc_id} outcome {outcome}'
            elif outcome == 'negotiated' and not existing_bond:
                new_kind = 'friends'
                bond_reason = f'negotiated {kind} #{enc_id}'
            if new_kind:
                db.execute(
                    'INSERT INTO social_bonds(first,second,kind,since,evaluated) VALUES(?,?,?,?,?)',
                    (first_p, second_p, new_kind, year, year),
                )
                db.execute(
                    '''INSERT INTO bond_history(first,second,year,old_kind,new_kind,reason)
                    VALUES(?,?,?,NULL,?,?)''',
                    (first_p, second_p, year, new_kind, bond_reason),
                )

        # Feed empirical observation into locally discovered spiritual principles if affinities interacted
        if (atech[3] and btech[3] and 0 < atech[3] < len(ROOT_NAMES) and 0 < btech[3] < len(ROOT_NAMES) and
                db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'").fetchone()):
            ca, cb = ROOT_NAMES[atech[3]], ROOT_NAMES[btech[3]]
            principle = db.execute(
                '''SELECT
                    d.id,
                    d.law_id
                FROM discovered_principles d
                JOIN world_laws l ON l.id=d.law_id
                WHERE d.site=? AND ((l.concept_a=? AND l.concept_b=?)
                                 OR (l.concept_a=? AND l.concept_b=?)) LIMIT 1''',
                (site, ca, cb, cb, ca),
            ).fetchone()
            if principle:
                strength, _, _ = spiritual_laws.resonance_modifier(db, ca, cb)
                db.execute(
                    '''INSERT INTO law_observations(principle,observer,site,year,measured_gain,measured_strain,note)
                    VALUES(?,?,?,?,?,?,?)''',
                    (principle[0], aid, site, year, strength,
                     astrain, f'encounter #{enc_id} ({kind})'),
                )
                db.execute(
                    'UPDATE discovered_principles SET confidence=min(100,confidence+2) WHERE id=?',
                    (principle[0],),
                )


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for eid, yr, site, kind, ini, resp, out, ic, rc, istr, rstr in page_rows(
        db,
        '''SELECT id,year,site,kind,initiator,respondent,outcome,
        initiator_cost,respondent_cost,initiator_strain,respondent_strain
        FROM spiritual_encounters
        WHERE initiator=? OR respondent=? ORDER BY year DESC,id DESC''',
        (person, person),
        page,
    ):
        print(f'  #{eid} year {yr} site #{site} | {kind}: #{ini} vs #{resp} -> {out} '
              f'(cost {ic}/{rc}, strain {istr}/{rstr})')


def inspect_site(db, site, page=1):
    """Inspect site.

    Parameters: db, site, page.
    """
    for eid, yr, kind, ini, resp, out in page_rows(
        db,
        '''SELECT id,year,kind,initiator,respondent,outcome
        FROM spiritual_encounters WHERE site=? ORDER BY year DESC,id DESC''',
        (site,),
        page,
    ):
        print(f'  #{eid} year {yr} | {kind}: #{ini} vs #{resp} -> {out}')
