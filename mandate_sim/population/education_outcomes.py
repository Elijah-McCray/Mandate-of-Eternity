"""Education outcomes, literacy progression, and mortal opportunity pathways.

Implements Section 053 of the Mandate of Eternity specification:
- Tracks youth and young-adult educational progress across settlements, linking
  reading circles, paper mills, and craft apprenticeships into measurable
  literacy, numeracy, and trade-readiness scores.
- Records career-pathway placements (`scholar`, `artisan`, `cultivator`, `steward`).
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE education_records(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    enrolled_year INTEGER NOT NULL,
    literacy INTEGER NOT NULL DEFAULT 22 CHECK(literacy BETWEEN 0 AND 100),
    numeracy INTEGER NOT NULL DEFAULT 20 CHECK(numeracy BETWEEN 0 AND 100),
    trade_readiness INTEGER NOT NULL DEFAULT 15 CHECK(trade_readiness BETWEEN 0 AND 100),
    pathway TEXT NOT NULL CHECK(pathway IN ('undecided','scholar','artisan','cultivator','steward')),
    updated_year INTEGER NOT NULL
);
CREATE INDEX edu_by_site ON education_records(settlement,pathway);
CREATE TABLE social_mobility_outcomes(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    prior_pathway TEXT NOT NULL,
    attained_pathway TEXT NOT NULL,
    literacy INTEGER NOT NULL CHECK(literacy BETWEEN 0 AND 100),
    numeracy INTEGER NOT NULL CHECK(numeracy BETWEEN 0 AND 100),
    trade_readiness INTEGER NOT NULL CHECK(trade_readiness BETWEEN 0 AND 100),
    sponsor INTEGER REFERENCES people(id),
    opening_kind TEXT NOT NULL CHECK(opening_kind IN ('skill_threshold','institutional_opening','sponsored_opening')),
    outcome TEXT NOT NULL CHECK(outcome IN ('advanced','blocked_capacity','declined')),
    UNIQUE(person,year,attained_pathway)
);
CREATE INDEX mobility_outcomes_by_person ON social_mobility_outcomes(person,year DESC);
CREATE INDEX mobility_outcomes_by_site ON social_mobility_outcomes(settlement,year DESC,outcome);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _site_learning_bonus(db, settlement):
    lit_bonus = 2
    num_bonus = 2
    if _has_table(db, 'reading_circles'):
        if db.execute(
            "SELECT 1 FROM reading_circles WHERE settlement=? AND status='active' LIMIT 1",
            (settlement,),
        ).fetchone():
            lit_bonus += 5
    if _has_table(db, 'paper_mills'):
        if db.execute(
            "SELECT 1 FROM paper_mills WHERE settlement=? AND status='active' LIMIT 1",
            (settlement,),
        ).fetchone():
            lit_bonus += 4
            num_bonus += 2
    if _has_table(db, 'archive_catalogs'):
        if db.execute(
            "SELECT 1 FROM archive_catalogs WHERE settlement=? AND status='curated' LIMIT 1",
            (settlement,),
        ).fetchone():
            lit_bonus += 4
            num_bonus += 3
    return lit_bonus, num_bonus


def _sponsor(db, person, settlement):
    """Return a real, strong social tie; never fabricate patronage."""
    if not _has_table(db, 'social_ties'):
        return None
    row = db.execute(
        '''SELECT t.target FROM social_ties t JOIN people p ON p.id=t.target
           WHERE t.actor=? AND p.death IS NULL AND p.home=?
             AND t.trust>=68 AND t.respect>=60 AND t.obligation>=18
           ORDER BY t.obligation DESC,t.trust DESC,t.target LIMIT 1''',
        (person, settlement),
    ).fetchone()
    return row[0] if row else None


def _record_mobility(db, year, person, settlement, old, new, lit, num, trd):
    if old == new or new == 'undecided':
        return 'advanced'
    sponsor = _sponsor(db, person, settlement)
    # Institutions have finite annual placement capacity; personal ties may
    # make a candidate visible, but cannot turn absent basic preparation into
    # advancement.  This keeps opportunity distinct from inherent worth.
    capacity = 3
    used = db.execute(
        '''SELECT count(*) FROM social_mobility_outcomes
           WHERE settlement=? AND year=? AND attained_pathway=? AND outcome='advanced' ''',
        (settlement, year, new),
    ).fetchone()[0]
    opening = 'sponsored_opening' if sponsor is not None else (
        'institutional_opening' if used else 'skill_threshold')
    outcome = 'advanced' if used < capacity else 'blocked_capacity'
    db.execute(
        '''INSERT OR IGNORE INTO social_mobility_outcomes
           (person,settlement,year,prior_pathway,attained_pathway,literacy,numeracy,
            trade_readiness,sponsor,opening_kind,outcome)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
        (person, settlement, year, old, new, lit, num, trd, sponsor, opening, outcome),
    )
    return outcome


def step_education(db, year, seed):
    """Enroll youth in education tracking and advance literacy and career pathways."""
    youths = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL AND (?-birth) BETWEEN 8 AND 24
             AND NOT EXISTS (SELECT 1 FROM education_records e WHERE e.person=people.id)
           ORDER BY birth DESC,id LIMIT 12''',
        (year,),
    ).fetchall()
    for pid, site, realm in youths:
        pathway = 'cultivator' if realm >= 1 else 'undecided'
        db.execute(
            '''INSERT OR IGNORE INTO education_records
               (person,settlement,enrolled_year,literacy,numeracy,trade_readiness,pathway,updated_year)
               VALUES(?,?,?,22,20,15,?,?)''',
            (pid, site, year, pathway, year),
        )

    rows = db.execute(
        '''SELECT e.person,e.settlement,e.literacy,e.numeracy,e.trade_readiness,
                  e.pathway,p.realm,p.death
           FROM education_records e JOIN people p ON p.id=e.person
           ORDER BY e.person LIMIT 48'''
    ).fetchall()
    for pid, site, lit, num, trd, pathway, realm, death in rows:
        if death is not None:
            continue
        rng = rng_for(seed, 'edu-step', pid, year)
        lit_b, num_b = _site_learning_bonus(db, site)
        trd_b = 3
        if _has_table(db, 'artisan_apprenticeships'):
            app = db.execute(
                "SELECT status,skill FROM artisan_apprenticeships WHERE apprentice=? ORDER BY id DESC LIMIT 1",
                (pid,),
            ).fetchone()
            if app:
                trd_b += 7 if app[0] == 'active' else 4

        new_lit = min(100, lit + lit_b + rng.randrange(4))
        new_num = min(100, num + num_b + rng.randrange(4))
        new_trd = min(100, trd + trd_b + rng.randrange(4))

        new_pathway = pathway
        if realm >= 1:
            new_pathway = 'cultivator'
        elif new_trd >= 70 and new_trd >= new_lit:
            new_pathway = 'artisan'
        elif new_lit >= 72 and new_num >= 65:
            new_pathway = 'scholar'
        elif new_num >= 62:
            new_pathway = 'steward'

        mobility_outcome = _record_mobility(db, year, pid, site, pathway, new_pathway,
                                            new_lit, new_num, new_trd)
        attained_pathway = new_pathway if mobility_outcome == 'advanced' else pathway
        db.execute(
            '''UPDATE education_records
               SET literacy=?,numeracy=?,trade_readiness=?,pathway=?,updated_year=?
               WHERE person=?''',
            (new_lit, new_num, new_trd, attained_pathway, year, pid),
        )


def step(world, year):
    if not rules.get(world.db, 'education-outcomes-enabled'):
        return
    step_education(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for pid, site, lit, num, trd, pathway, yr in page_rows(
        db,
        '''SELECT person,settlement,literacy,numeracy,trade_readiness,pathway,updated_year
           FROM education_records ORDER BY literacy DESC,trade_readiness DESC,person''',
        (),
        page,
    ):
        print(
            f'Edu #{pid} site #{site} [{pathway}] yr {yr} '
            f'| lit {lit}% num {num}% trade {trd}%'
        )


def inspect_mobility(db, person, page=1):
    """Display actual advancement attempts, including finite-capacity blocks."""
    for yr, old, new, sponsor, opening, outcome in page_rows(
        db,
        '''SELECT year,prior_pathway,attained_pathway,sponsor,opening_kind,outcome
           FROM social_mobility_outcomes WHERE person=? ORDER BY year DESC,id DESC''',
        (person,), page,
    ):
        print(f'Mobility year {yr}: {old} -> {new} | {outcome} via {opening}' +
              (f' | sponsor #{sponsor}' if sponsor is not None else ''))
