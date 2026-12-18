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

ROOT_NAMES = ('None','Metal','Wood','Water','Fire','Earth','Lightning','Ice','Wind','Space')
KINDS = ('formal_duel','ward_contest','rivalry_clash','perception_test','territorial_dispute')


def _best_technique(db, pid):
    row = db.execute(
        '''SELECT k.technique,k.mastery,t.power,t.affinity FROM knowledge k
        JOIN techniques t ON t.id=k.technique
        WHERE k.person=? ORDER BY k.mastery DESC,t.power DESC,k.technique LIMIT 1''',
        (pid,),
    ).fetchone()
    return row if row else (None, 0, 0, 0)


def _combat_score(db, pid, realm, strength, comp, tech_row, opp_affinity):
    tid, mastery, power, aff = tech_row
    base = realm * 22 + strength // 3 + comp // 4 + mastery // 2 + power // 3
    if aff and opp_affinity and 0 < aff < len(ROOT_NAMES) and 0 < opp_affinity < len(ROOT_NAMES):
        s, _, _ = spiritual_laws.resonance_modifier(db, ROOT_NAMES[aff], ROOT_NAMES[opp_affinity])
        base += s // 2
    return max(1, base)


def step(w, year):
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
            '''SELECT p.id,p.realm,p.strength,p.comprehension,p.ambition,p.loyalty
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
        ascore = _combat_score(db, aid, arealm, astr, acomp, atech, btech[3]) + rng.randrange(-10, 11)
        bscore = _combat_score(db, bid, brealm, bstr, bcomp, btech, atech[3]) + rng.randrange(-10, 11)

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

        # Record bounded witness impressions (uncertain observation, not true stats)
        witnesses = db.execute(
            '''SELECT id,comprehension FROM people WHERE death IS NULL AND home=?
            AND id NOT IN (?,?) ORDER BY id LIMIT 4''',
            (site, aid, bid),
        ).fetchall()
        true_winner = aid if outcome == 'initiator_prevailed' else (bid if outcome == 'respondent_prevailed' else None)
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


def inspect(db, person, page=1):
    rows = db.execute(
        '''SELECT id,year,site,kind,initiator,respondent,outcome,
        initiator_cost,respondent_cost,initiator_strain,respondent_strain
        FROM spiritual_encounters
        WHERE initiator=? OR respondent=? ORDER BY year DESC,id DESC''',
        (person, person),
    ).fetchall()
    shown, more = page_rows(rows, page)
    if not shown:
        print(f'No spiritual encounters recorded for person #{person}.')
        return
    print(f'Spiritual encounters for person #{person}:')
    for eid, yr, site, kind, ini, resp, out, ic, rc, istr, rstr in shown:
        print(f'  #{eid} year {yr} site #{site} | {kind}: #{ini} vs #{resp} -> {out} '
              f'(cost {ic}/{rc}, strain {istr}/{rstr})')
    if more:
        print(f'More encounters on page {page+1}.')


def inspect_site(db, site, page=1):
    rows = db.execute(
        '''SELECT id,year,kind,initiator,respondent,outcome
        FROM spiritual_encounters WHERE site=? ORDER BY year DESC,id DESC''',
        (site,),
    ).fetchall()
    shown, more = page_rows(rows, page)
    if not shown:
        print(f'No spiritual encounters recorded at settlement #{site}.')
        return
    print(f'Spiritual encounters at settlement #{site}:')
    for eid, yr, kind, ini, resp, out in shown:
        print(f'  #{eid} year {yr} | {kind}: #{ini} vs #{resp} -> {out}')
    if more:
        print(f'More encounters on page {page+1}.')
