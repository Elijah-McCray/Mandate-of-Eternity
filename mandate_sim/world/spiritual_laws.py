"""Hidden deterministic spiritual laws and in-world principle discovery."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE world_laws(
    id INTEGER PRIMARY KEY,
    family TEXT NOT NULL CHECK(family IN (
        'elemental_resonance','elemental_restraint','polarity_balance',
        'energy_conversion','field_attunement','preservation','boundary_law'
    )),
    concept_a TEXT NOT NULL,
    concept_b TEXT NOT NULL,
    operator TEXT NOT NULL CHECK(operator IN (
        'reduce_loss','boost_coherence','dampen_strain',
        'convert_pool','stabilize_vessel','bound_transfer'
    )),
    hidden_strength INTEGER NOT NULL CHECK(hidden_strength BETWEEN 1 AND 35),
    hidden_cost INTEGER NOT NULL CHECK(hidden_cost BETWEEN 1 AND 25),
    hidden_risk INTEGER NOT NULL CHECK(hidden_risk BETWEEN 0 AND 20),
    enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
    regime_year INTEGER NOT NULL DEFAULT 0,
    UNIQUE(family,concept_a,concept_b,operator)
);
CREATE TABLE discovered_principles(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES settlements(id),
    discoverer INTEGER NOT NULL REFERENCES people(id),
    law_id INTEGER NOT NULL REFERENCES world_laws(id),
    local_name TEXT NOT NULL,
    observed_effect INTEGER NOT NULL CHECK(observed_effect BETWEEN 1 AND 50),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 5 AND 100),
    discovered_year INTEGER NOT NULL,
    independent_of INTEGER REFERENCES discovered_principles(id),
    UNIQUE(site,law_id)
);
CREATE INDEX principles_by_law ON discovered_principles(law_id,discovered_year);
CREATE INDEX principles_by_site ON discovered_principles(site,discovered_year DESC,id DESC);
CREATE TABLE law_observations(
    id INTEGER PRIMARY KEY,
    principle INTEGER NOT NULL REFERENCES discovered_principles(id),
    observer INTEGER NOT NULL REFERENCES people(id),
    site INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    measured_gain INTEGER NOT NULL,
    measured_strain INTEGER NOT NULL CHECK(measured_strain>=0),
    note TEXT NOT NULL
);
CREATE INDEX law_obs_by_principle ON law_observations(principle,year DESC,id DESC);
"""

CURATED_LAWS = (
    ('elemental_resonance','Water','Wood','reduce_loss',12,4,2),
    ('elemental_resonance','Wood','Fire','boost_coherence',14,5,3),
    ('elemental_resonance','Fire','Earth','stabilize_vessel',11,5,2),
    ('elemental_resonance','Earth','Metal','dampen_strain',13,4,2),
    ('elemental_resonance','Metal','Water','reduce_loss',12,4,2),
    ('elemental_restraint','Water','Fire','dampen_strain',15,6,5),
    ('elemental_restraint','Metal','Wood','bound_transfer',14,7,5),
    ('polarity_balance','Yin','Yang','stabilize_vessel',18,6,4),
    ('polarity_balance','Stillness','Motion','dampen_strain',13,5,2),
    ('energy_conversion','AmbientQi','BodyEssence','convert_pool',16,8,4),
    ('energy_conversion','RefinedQi','SoulCoherence','convert_pool',17,9,6),
    ('field_attunement','SpiritVein','Meridian','reduce_loss',15,5,3),
    ('field_attunement','CelestialCycle','Formation','boost_coherence',16,7,4),
    ('preservation','JadeVessel','Scripture','stabilize_vessel',14,4,1),
    ('preservation','MineralSalt','HerbEssence','stabilize_vessel',12,3,1),
    ('boundary_law','SpaceFold','Container','bound_transfer',20,12,8),
    ('boundary_law','TimeFlow','Seclusion','bound_transfer',18,14,10),
)

LOCAL_PREFIXES = ('Quiet','Clear','Deep','Balanced','Refined','Harmonic','Subtle','Measured')
LOCAL_NOUNS = ('Principle','Maxim','Accord','Cadence','Canon','Rule','Observation','Thesis')


def install(db, year, seed):
    if db.execute('SELECT 1 FROM world_laws LIMIT 1').fetchone():
        return
    rng = rng_for(seed, 'world-laws', 0, 0)
    rows = []
    for idx, (family, a, b, op, base_s, base_c, base_r) in enumerate(CURATED_LAWS, 1):
        strength = max(1, min(35, base_s + rng.randrange(-3, 5)))
        cost = max(1, min(25, base_c + rng.randrange(-2, 4)))
        risk = max(0, min(20, base_r + rng.randrange(-1, 3)))
        rows.append((idx, family, a, b, op, strength, cost, risk, 1, year))
    db.executemany(
        '''INSERT OR IGNORE INTO world_laws
        (id,family,concept_a,concept_b,operator,hidden_strength,hidden_cost,hidden_risk,enabled,regime_year)
        VALUES(?,?,?,?,?,?,?,?,?,?)''',
        rows,
    )


def resonance_modifier(db, concept_a, concept_b=None):
    """Authoritative deterministic engine lookup; never exposed directly to NPCs."""
    if concept_b:
        row = db.execute(
            '''SELECT hidden_strength,hidden_cost,hidden_risk FROM world_laws
            WHERE enabled=1 AND ((concept_a=? AND concept_b=?) OR (concept_a=? AND concept_b=?))
            ORDER BY id LIMIT 1''',
            (concept_a, concept_b, concept_b, concept_a),
        ).fetchone()
    else:
        row = db.execute(
            '''SELECT hidden_strength,hidden_cost,hidden_risk FROM world_laws
            WHERE enabled=1 AND (concept_a=? OR concept_b=?) ORDER BY id LIMIT 1''',
            (concept_a, concept_a),
        ).fetchone()
    return row if row else (0, 0, 0)


def step(w, year):
    db = w.db
    seed = int(w.meta('seed'))
    install(db, year, seed)
    # Candidate scholars/cultivators with high comprehension who are alive, present, and unreserved
    candidates = db.execute(
        '''SELECT p.id,p.home,p.comprehension,p.realm FROM people p
        WHERE p.death IS NULL AND p.home IS NOT NULL AND p.comprehension>=72
        AND NOT EXISTS (SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
        ORDER BY p.comprehension DESC,p.id LIMIT 18'''
    ).fetchall()
    if not candidates:
        return
    laws = db.execute(
        'SELECT id,family,concept_a,concept_b,operator,hidden_strength,hidden_risk FROM world_laws WHERE enabled=1 ORDER BY id'
    ).fetchall()
    if not laws:
        return
    for pid, site, comp, realm in candidates:
        rng = rng_for(seed, 'law-observe', pid, year)
        if rng.randrange(100) >= 6 + min(10, (comp - 70) // 3 + realm):
            continue
        law_id, family, a, b, op, h_strength, h_risk = laws[rng.randrange(len(laws))]
        existing = db.execute(
            'SELECT id,observed_effect,confidence FROM discovered_principles WHERE site=? AND law_id=?',
            (site, law_id),
        ).fetchone()
        noise = rng.randrange(-4, 5)
        measured = max(1, min(50, h_strength + noise))
        strain = max(0, h_risk + rng.randrange(-1, 3))
        if existing:
            princ_id, old_eff, conf = existing
            new_eff = max(1, min(50, (old_eff * 2 + measured) // 3))
            new_conf = min(100, conf + 4 + (comp >= 85) * 3)
            db.execute(
                'UPDATE discovered_principles SET observed_effect=?,confidence=? WHERE id=?',
                (new_eff, new_conf, princ_id),
            )
            db.execute(
                '''INSERT INTO law_observations(principle,observer,site,year,measured_gain,measured_strain,note)
                VALUES(?,?,?,?,?,?,?)''',
                (princ_id, pid, site, year, measured, strain, f'corroborated {a}-{b} {op}'),
            )
        else:
            prior = db.execute(
                'SELECT id FROM discovered_principles WHERE law_id=? ORDER BY discovered_year,id LIMIT 1',
                (law_id,),
            ).fetchone()
            local_name = (
                f"{LOCAL_PREFIXES[rng.randrange(len(LOCAL_PREFIXES))]} "
                f"{a}-{b} {LOCAL_NOUNS[rng.randrange(len(LOCAL_NOUNS))]}"
            )
            princ_id = db.execute(
                '''INSERT INTO discovered_principles
                (site,discoverer,law_id,local_name,observed_effect,confidence,discovered_year,independent_of)
                VALUES(?,?,?,?,?,?,?,?)''',
                (site, pid, law_id, local_name, measured, 25 + min(20, (comp - 70) // 2),
                 year, prior[0] if prior else None),
            ).lastrowid
            db.execute(
                '''INSERT INTO law_observations(principle,observer,site,year,measured_gain,measured_strain,note)
                VALUES(?,?,?,?,?,?,?)''',
                (princ_id, pid, site, year, measured, strain, f'initial empirical observation of {family}'),
            )
            record(db, year, 'principle_discovered', pid,
                   f'formulated {local_name} at settlement #{site} (independent observation)')


def inspect(db, page=1):
    """Authoritative observer view of hidden world laws and independent discoveries."""
    rows = db.execute(
        '''SELECT l.id,l.family,l.concept_a,l.concept_b,l.operator,
        l.hidden_strength,l.hidden_cost,l.hidden_risk,l.enabled,
        (SELECT count(*) FROM discovered_principles d WHERE d.law_id=l.id)
        FROM world_laws l ORDER BY l.id'''
    ).fetchall()
    shown, more = page_rows(rows, page)
    if not shown:
        print('No spiritual laws recorded on this page.')
        return
    print('Authoritative world laws (hidden from NPCs):')
    for lid, fam, a, b, op, s, c, r, en, disc in shown:
        state = 'active' if en else 'disabled'
        print(f'  Law #{lid} [{state}] {fam}: {a} <-> {b} ({op}) | strength {s} cost {c} risk {r} | '
              f'{disc} local discoveries')
    if more:
        print(f'More laws on page {page+1}.')


def inspect_site(db, site, page=1):
    """In-world discovered principles known at a specific settlement."""
    rows = db.execute(
        '''SELECT d.id,d.local_name,d.discoverer,d.discovered_year,d.observed_effect,
        d.confidence,d.independent_of,
        (SELECT count(*) FROM law_observations o WHERE o.principle=d.id)
        FROM discovered_principles d WHERE d.site=? ORDER BY d.discovered_year DESC,d.id DESC''',
        (site,),
    ).fetchall()
    shown, more = page_rows(rows, page)
    if not shown:
        print(f'No discovered principles recorded at settlement #{site}.')
        return
    print(f'Discovered principles at settlement #{site}:')
    for pid, name, disc, yr, eff, conf, indep, obs in shown:
        tag = f' (observer note: equivalent to principle #{indep})' if indep else ''
        print(f'  #{pid} {name} | by person #{disc} in year {yr} | observed +{eff} '
              f'| confidence {conf}% ({obs} obs){tag}')
    if more:
        print(f'More principles on page {page+1}.')
