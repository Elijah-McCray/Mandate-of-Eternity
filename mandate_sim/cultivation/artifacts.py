"""Crafted cultivation implements with durable ownership and provenance."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.fauna import infuse
from mandate_sim.economy.workshops import adjust as craft_material
from mandate_sim.population.expertise import proficiency
from mandate_sim.society.society import rng_for
from mandate_sim.world.rules import get


SCHEMA = """
CREATE TABLE artifacts(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, maker INTEGER NOT NULL REFERENCES people(id),
    patron INTEGER NOT NULL REFERENCES organizations(id), owner INTEGER REFERENCES people(id),
    created INTEGER NOT NULL, affinity INTEGER NOT NULL, quality INTEGER NOT NULL CHECK(quality>0),
    durability INTEGER NOT NULL CHECK(durability BETWEEN 0 AND 100), lost INTEGER,
    CHECK(lost IS NULL OR owner IS NULL)
);
CREATE INDEX artifacts_owner ON artifacts(owner,id) WHERE lost IS NULL;
CREATE INDEX artifacts_patron ON artifacts(patron,created DESC);
CREATE TABLE artifact_provenance(
    id INTEGER PRIMARY KEY, artifact INTEGER NOT NULL REFERENCES artifacts(id), year INTEGER NOT NULL,
    action TEXT NOT NULL, person INTEGER REFERENCES people(id), settlement INTEGER REFERENCES settlements(id)
);
CREATE INDEX provenance_artifact ON artifact_provenance(artifact,year,id);
"""

REFINEMENT_SCHEMA = """
CREATE TABLE artifact_growth(
    artifact INTEGER PRIMARY KEY REFERENCES artifacts(id),
    stage INTEGER NOT NULL CHECK(stage BETWEEN 0 AND 3),
    resonance INTEGER NOT NULL CHECK(resonance BETWEEN 0 AND 100),
    last_year INTEGER NOT NULL,
    certainty TEXT NOT NULL CHECK(certainty IN ('observed','reconstructed'))
);
CREATE TABLE artifact_growth_history(
    id INTEGER PRIMARY KEY,
    artifact INTEGER NOT NULL REFERENCES artifacts(id),
    year INTEGER NOT NULL,
    owner INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    owner_realm INTEGER NOT NULL,
    quality INTEGER NOT NULL CHECK(quality>0),
    resonance_gain INTEGER NOT NULL CHECK(resonance_gain>0),
    resonance_before INTEGER NOT NULL CHECK(resonance_before BETWEEN 0 AND 100),
    resonance_after INTEGER NOT NULL CHECK(resonance_after BETWEEN resonance_before AND 100),
    stage_before INTEGER NOT NULL CHECK(stage_before BETWEEN 0 AND 3),
    stage_after INTEGER NOT NULL CHECK(stage_after BETWEEN stage_before AND 3),
    UNIQUE(artifact,year)
);
CREATE INDEX artifact_growth_timeline ON artifact_growth_history(artifact,year DESC,id);
CREATE INDEX artifact_growth_by_owner ON artifact_growth_history(owner,year DESC,id);
CREATE INDEX artifact_growth_stage ON artifact_growth(stage,artifact);

-- A design is deliberately separate from the durable item.  This permits a
-- sect to own a diagram without claiming that every later implement has the
-- same provenance or capabilities.
CREATE TABLE artifact_blueprints(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN (
        'cultivation_instrument','spiritual_sensor','preservation_vessel',
        'record_holder','storage_vessel','communication_relay','warding_focus'
    )),
    version INTEGER NOT NULL CHECK(version>0),
    designer INTEGER NOT NULL REFERENCES people(id),
    created INTEGER NOT NULL,
    affinity INTEGER NOT NULL,
    effect_kind TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0),
    limitation TEXT NOT NULL,
    parent INTEGER REFERENCES artifact_blueprints(id),
    status TEXT NOT NULL DEFAULT 'validated' CHECK(status IN ('draft','validated','retired')),
    UNIQUE(name,version)
);
CREATE INDEX artifact_blueprint_catalog ON artifact_blueprints(category,status,created DESC);
CREATE TABLE artifact_blueprint_components(
    blueprint INTEGER NOT NULL REFERENCES artifact_blueprints(id),
    slot TEXT NOT NULL,
    required_property TEXT NOT NULL,
    compatible_material TEXT NOT NULL,
    min_grade INTEGER NOT NULL CHECK(min_grade BETWEEN 1 AND 100),
    max_grade INTEGER NOT NULL CHECK(max_grade BETWEEN min_grade AND 100),
    replaceable INTEGER NOT NULL CHECK(replaceable IN (0,1)),
    PRIMARY KEY(blueprint,slot)
);
CREATE TABLE artifact_instances(
    artifact INTEGER PRIMARY KEY REFERENCES artifacts(id),
    blueprint INTEGER NOT NULL REFERENCES artifact_blueprints(id),
    blueprint_version INTEGER NOT NULL CHECK(blueprint_version>0),
    custodian INTEGER REFERENCES people(id),
    installed_capacity INTEGER NOT NULL CHECK(installed_capacity>=0),
    stored_charge INTEGER NOT NULL DEFAULT 0 CHECK(stored_charge>=0),
    binding_state TEXT NOT NULL DEFAULT 'unbound' CHECK(binding_state IN ('unbound','bound','severed')),
    unique_scope TEXT CHECK(unique_scope IN ('world','site','lineage')),
    destroyed INTEGER,
    CHECK(stored_charge<=installed_capacity)
);
CREATE INDEX artifact_instance_custody ON artifact_instances(custodian,destroyed,artifact);
CREATE TABLE artifact_components(
    id INTEGER PRIMARY KEY,
    artifact INTEGER NOT NULL REFERENCES artifacts(id),
    slot TEXT NOT NULL,
    material TEXT NOT NULL,
    grade INTEGER NOT NULL CHECK(grade BETWEEN 1 AND 100),
    source_settlement INTEGER REFERENCES settlements(id),
    installed INTEGER NOT NULL,
    removed INTEGER,
    condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100),
    provenance TEXT NOT NULL,
    CHECK(removed IS NULL OR removed>=installed),
    UNIQUE(artifact,slot,installed)
);
CREATE INDEX artifact_component_history ON artifact_components(artifact,slot,installed DESC);
CREATE TABLE artifact_bindings(
    artifact INTEGER NOT NULL REFERENCES artifacts(id),
    owner INTEGER NOT NULL REFERENCES people(id),
    bound INTEGER NOT NULL,
    severed INTEGER,
    compatibility INTEGER NOT NULL CHECK(compatibility BETWEEN 0 AND 100),
    terms TEXT NOT NULL,
    consented INTEGER NOT NULL CHECK(consented IN (0,1)),
    PRIMARY KEY(artifact,bound),
    CHECK(severed IS NULL OR severed>=bound)
);
CREATE UNIQUE INDEX active_artifact_binding ON artifact_bindings(artifact) WHERE severed IS NULL;
CREATE TABLE artifact_appraisals(
    id INTEGER PRIMARY KEY,
    artifact INTEGER NOT NULL REFERENCES artifacts(id),
    appraiser INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    claimed_quality INTEGER NOT NULL CHECK(claimed_quality BETWEEN 1 AND 100),
    estimated_capacity INTEGER NOT NULL CHECK(estimated_capacity>=0),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    signature_claim TEXT,
    verified INTEGER NOT NULL CHECK(verified IN (0,1)),
    UNIQUE(artifact,appraiser,year)
);
CREATE INDEX artifact_appraisal_timeline ON artifact_appraisals(artifact,year DESC,id);
CREATE TABLE artifact_spirits(
    artifact INTEGER PRIMARY KEY REFERENCES artifacts(id),
    awakened INTEGER NOT NULL,
    disposition TEXT NOT NULL,
    memory_limit INTEGER NOT NULL CHECK(memory_limit>=0),
    status TEXT NOT NULL CHECK(status IN ('active','dormant','ended')),
    ended INTEGER
);
"""

MODELS = ('Jade Focus', 'Spirit Compass', 'Meridian Ring', 'Stillness Bell', 'Resonance Tablet')
GROWTH_STAGES = ('unattuned', 'resonant', 'bonded', 'living treasure')

BLUEPRINT_PROFILE = {
    'Jade Focus': ('cultivation_instrument', 'practice stabilization', 'only assists one uninterrupted practice'),
    'Spirit Compass': ('spiritual_sensor', 'nearby field sensing', 'cannot reveal hidden persons or distant sites'),
    'Meridian Ring': ('cultivation_instrument', 'meridian circulation', 'requires matching root affinity'),
    'Stillness Bell': ('warding_focus', 'quiet field', 'affects only its present settlement'),
    'Resonance Tablet': ('record_holder', 'recorded principle replay', 'contains only deliberately inscribed impressions'),
}


def ensure_blueprint(db, year, name, designer, affinity, quality):
    """Return a validated versioned blueprint suitable for one forged model."""
    row = db.execute('''SELECT id,version FROM artifact_blueprints
        WHERE name=? AND status='validated' ORDER BY version DESC,id DESC LIMIT 1''', (name,)).fetchone()
    if row:
        return row
    category, effect, limitation = BLUEPRINT_PROFILE.get(
        name, ('cultivation_instrument', 'bounded Qi handling', 'requires compatible supervised use'))
    capacity = max(1, min(100, quality * 2))
    bid = db.execute('''INSERT INTO artifact_blueprints
        (name,category,version,designer,created,affinity,effect_kind,capacity,limitation,status)
        VALUES(?,?,1,?,?,?,?,?,?,'validated')''',
        (name, category, designer, year, affinity, effect, capacity, limitation)).lastrowid
    # Grade ranges encode compatibility: a delicate resonant core can reject a
    # merely rarer but overbearing component.
    db.executemany('''INSERT INTO artifact_blueprint_components
        (blueprint,slot,required_property,compatible_material,min_grade,max_grade,replaceable)
        VALUES(?,?,?,?,?,?,?)''', (
            (bid, 'vessel', 'stable containment', 'refined ore', max(1, quality // 3), 100, 0),
            (bid, 'resonant_core', 'affinity resonance', 'spirit material', max(1, quality // 2), min(100, quality + 30), 1),
            (bid, 'inscription', 'legible intent', 'jade fitting', 1, min(100, quality + 45), 1),
        ))
    return bid, 1


def install_instance(db, year, artifact, name, maker, affinity, quality, settlement):
    """Install an item's actual, finite components after a successful forge."""
    blueprint, version = ensure_blueprint(db, year, name, maker, affinity, quality)
    capacity = max(1, min(100, quality * 2))
    db.execute('''INSERT OR IGNORE INTO artifact_instances
        (artifact,blueprint,blueprint_version,custodian,installed_capacity,stored_charge)
        VALUES(?,?,?,?,?,0)''', (artifact, blueprint, version, maker, capacity))
    components = (
        ('vessel', 'refined ore', max(1, min(100, quality)), 'municipal forge escrow'),
        ('resonant_core', 'spirit material', max(1, min(100, quality // 2 + 12)), 'attuned forging input'),
        ('inscription', 'jade fitting', max(1, min(100, quality // 2)), 'maker inscription'),
    )
    for slot, material, grade, provenance_note in components:
        db.execute('''INSERT OR IGNORE INTO artifact_components
            (artifact,slot,material,grade,source_settlement,installed,condition,provenance)
            VALUES(?,?,?,?,?,?,100,?)''',
            (artifact, slot, material, grade, settlement, year, provenance_note))


def bind_owner(db, year, artifact, owner, compatibility, terms, consented=True):
    """Create an explicit, willing life-binding; ownership alone never binds."""
    if not consented or not 0 <= compatibility <= 100:
        return False
    item = db.execute('''SELECT a.owner,i.destroyed FROM artifacts a JOIN artifact_instances i ON i.artifact=a.id
        WHERE a.id=? AND a.lost IS NULL''', (artifact,)).fetchone()
    if item is None or item[0] != owner or item[1] is not None:
        return False
    if db.execute('SELECT 1 FROM artifact_bindings WHERE artifact=? AND severed IS NULL', (artifact,)).fetchone():
        return False
    db.execute('''INSERT INTO artifact_bindings(artifact,owner,bound,compatibility,terms,consented)
        VALUES(?,?,?,?,?,1)''', (artifact, owner, year, compatibility, terms[:240]))
    db.execute("UPDATE artifact_instances SET binding_state='bound',custodian=? WHERE artifact=?", (owner, artifact))
    provenance(db, year, artifact, 'willingly_bound', owner,
               db.execute('SELECT home FROM people WHERE id=?', (owner,)).fetchone()[0])
    return True


def appraise(db, year, artifact, appraiser):
    """Record bounded, uncertain evidence rather than revealing an item's truth."""
    row = db.execute('''SELECT a.quality,i.installed_capacity,p.comprehension FROM artifacts a
        JOIN artifact_instances i ON i.artifact=a.id JOIN people p ON p.id=?
        WHERE a.id=?''', (appraiser, artifact)).fetchone()
    if row is None:
        return None
    quality, capacity, skill = row
    rng = rng_for(year, 'artifact-appraisal', artifact, appraiser)
    uncertainty = max(2, 28 - skill // 5)
    estimate = max(1, min(100, quality + rng.randrange(-uncertainty, uncertainty + 1)))
    cap_estimate = max(0, capacity + rng.randrange(-uncertainty * 2, uncertainty * 2 + 1))
    confidence = min(95, 35 + skill // 2)
    db.execute('''INSERT OR REPLACE INTO artifact_appraisals
        (artifact,appraiser,year,claimed_quality,estimated_capacity,confidence,signature_claim,verified)
        VALUES(?,?,?,?,?,?,?,?)''',
        (artifact, appraiser, year, estimate, cap_estimate, confidence,
         'maker signature observed' if skill >= 55 else None, int(skill >= 85 and uncertainty <= 8)))
    return estimate, cap_estimate, confidence


def charge_instance(db, year, artifact, amount, actor, settlement):
    """Deposit finite Qi in an installed vessel, never creating overflow."""
    if amount <= 0:
        return 0
    row = db.execute('''SELECT installed_capacity,stored_charge,destroyed FROM artifact_instances
        WHERE artifact=?''', (artifact,)).fetchone()
    if row is None or row[2] is not None:
        return 0
    accepted = min(amount, row[0] - row[1])
    if accepted:
        db.execute('UPDATE artifact_instances SET stored_charge=stored_charge+? WHERE artifact=?',
                   (accepted, artifact))
        provenance(db, year, artifact, 'charged', actor, settlement)
    return accepted


def replace_component(db, year, artifact, slot, material, grade, source_settlement, actor):
    """Replace only a declared compatible, replaceable component slot.

    The retired component remains in the historical ledger.  A higher grade
    outside the blueprint's allowed range is rejected rather than treated as
    an unconditional upgrade.
    """
    if not 1 <= grade <= 100:
        return False
    rule = db.execute('''SELECT c.compatible_material,c.min_grade,c.max_grade,c.replaceable
        FROM artifact_instances i JOIN artifact_blueprint_components c ON c.blueprint=i.blueprint
        WHERE i.artifact=? AND c.slot=? AND i.destroyed IS NULL''', (artifact, slot)).fetchone()
    if rule is None or not rule[3] or rule[0] != material or not rule[1] <= grade <= rule[2]:
        return False
    db.execute('''UPDATE artifact_components SET removed=?,condition=0
        WHERE artifact=? AND slot=? AND removed IS NULL''', (year, artifact, slot))
    db.execute('''INSERT INTO artifact_components
        (artifact,slot,material,grade,source_settlement,installed,condition,provenance)
        VALUES(?,?,?,?,?,?,100,'lawful replacement')''',
        (artifact, slot, material, grade, source_settlement, year))
    provenance(db, year, artifact, f'replaced_{slot}', actor, source_settlement)
    return True


def salvage(db, year, artifact, actor, settlement):
    """Retire a destroyed implement and return only bounded surviving parts."""
    row = db.execute('''SELECT a.durability,i.destroyed FROM artifacts a JOIN artifact_instances i ON i.artifact=a.id
        WHERE a.id=? AND a.lost IS NULL''', (artifact,)).fetchone()
    if row is None or row[1] is not None or row[0] > 0:
        return ()
    parts = db.execute('''SELECT material,grade,condition FROM artifact_components
        WHERE artifact=? AND removed IS NULL ORDER BY id''', (artifact,)).fetchall()
    # Each component is consumed by retirement; at most one degraded salvage
    # unit per physical component can leave the artifact ledger.
    recovered = tuple((material, max(1, grade * condition // 100))
                      for material, grade, condition in parts if condition >= 20)
    db.execute('UPDATE artifact_components SET removed=?,condition=0 WHERE artifact=? AND removed IS NULL',
               (year, artifact))
    db.execute('UPDATE artifact_instances SET stored_charge=0,destroyed=? WHERE artifact=?', (year, artifact))
    db.execute('UPDATE artifacts SET owner=NULL,lost=? WHERE id=?', (year, artifact))
    provenance(db, year, artifact, 'salvaged', actor, settlement)
    return recovered


def provenance(db, year, aid, action, person, settlement):
    """Provenance.

    Parameters: db, year, aid, action, person, settlement.
    """
    db.execute('''INSERT INTO artifact_provenance(artifact,year,action,person,settlement)
        VALUES(?,?,?,?,?)''', (aid, year, action, person, settlement))
    record(db, year, f'artifact_{action}', person,
           f'Artifact #{aid} {action} in settlement #{settlement}')


def train(db, year, preset):
    """Train.

    Parameters: db, year, preset.
    """
    db.execute('CREATE TEMP TABLE IF NOT EXISTS implements(owner INTEGER PRIMARY KEY,id INTEGER,gain INTEGER)')
    db.execute('DELETE FROM implements')
    db.execute('''INSERT INTO implements
        WITH candidates AS (
            SELECT a.owner,a.id,a.quality/3+1+g.stage*2 AS bonus,row_number() OVER(
                PARTITION BY a.owner ORDER BY a.quality DESC,a.durability DESC,a.id
            ) AS rank
            FROM artifacts a JOIN artifact_growth g ON g.artifact=a.id
            JOIN people p ON p.id=a.owner
            JOIN ordinary_practice pr ON pr.person=p.id AND pr.year=? AND pr.outcome='practiced'
            WHERE a.lost IS NULL AND a.durability>0 AND p.death IS NULL
                AND p.realm<10 AND ?-p.birth>=14
                AND (p.root>0 OR p.physique>0) AND (a.affinity=0 OR a.affinity=p.root OR p.physique>0)
                AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
                AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
                AND NOT EXISTS (SELECT 1 FROM away_residents v WHERE v.person=p.id)
                AND NOT EXISTS (SELECT 1 FROM practice_reservations r
                    WHERE r.person=p.id AND r.released IS NULL)
                AND (?<>'dawn' OR EXISTS (SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.mastery>=15))
        ) SELECT owner,id,bonus FROM candidates WHERE rank=1''', (year, year, preset))
    db.execute('''UPDATE people SET progress=progress+i.gain FROM implements i WHERE people.id=i.owner''')
    db.execute('UPDATE artifacts SET durability=durability-1 WHERE id IN (SELECT id FROM implements)')
    for owner, aid, quality, realm, home in db.execute('''SELECT
        i.owner,
        i.id,
        a.quality,
        p.realm,
        p.home
    FROM implements i JOIN artifacts a ON a.id=i.id JOIN people p ON p.id=i.owner
            ORDER BY i.id''').fetchall():
        growth = db.execute(
            'SELECT stage,resonance FROM artifact_growth WHERE artifact=?', (aid,)).fetchone()
        if growth is None:
            continue
        stage_before, resonance_before = growth
        gain = 1 + realm + quality // 20
        resonance_after = min(100, resonance_before + gain)
        stage_after = stage_before
        for next_stage, threshold in enumerate((20, 45, 75), start=1):
            if resonance_after >= threshold and next_stage > stage_after and (next_stage < 3 or realm >= 2):
                stage_after = next_stage
        db.execute('''UPDATE artifact_growth SET stage=?,resonance=?,last_year=?,certainty='observed'
            WHERE artifact=?''', (stage_after, resonance_after, year, aid))
        db.execute('''INSERT INTO artifact_growth_history
            (artifact,year,owner,settlement,owner_realm,quality,resonance_gain,resonance_before,resonance_after,
             stage_before,stage_after) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                   (aid, year, owner, home, realm, quality, gain, resonance_before, resonance_after, stage_before, stage_after))
        if stage_after > stage_before:
            db.execute('UPDATE artifacts SET quality=quality+? WHERE id=?',
                       (stage_after - stage_before, aid))
            db.execute('UPDATE artifacts SET durability=min(100,durability+?) WHERE id=?',
                       (5 * (stage_after - stage_before), aid))
            if stage_after == 3:
                provenance(db, year, aid, 'awakened', owner,
                           db.execute('SELECT home FROM people WHERE id=?', (owner,)).fetchone()[0])
                # Consciousness is not implied by quality or age.  It only
                # arises under an enabled setting and records a separate,
                # vessel-limited agent state.
                # Artifact lineages are the existing optional world law for
                # extraordinary treasures; worlds that disable it never gain
                # a conscious vessel merely through ordinary practice.
                if get(db, 'artifact-lineages-enabled'):
                    db.execute('''INSERT OR IGNORE INTO artifact_spirits
                        (artifact,awakened,disposition,memory_limit,status)
                        VALUES(?,?,?,?,'active')''',
                        (aid, year, ('reserved', 'curious', 'steadfast')[aid % 3],
                         min(100, 12 + quality)))


def settle_ownership(db, year):
    """Settle ownership.

    Parameters: db, year.
    """
    from mandate_sim.population.legacies import custodian

    stranded = db.execute('''SELECT
        a.id,
        a.owner,
        o.home,
        o.leader,
        o.dissolved,
        p.home,
        a.affinity
    FROM artifacts a JOIN organizations o ON o.id=a.patron JOIN people p ON p.id=a.owner
        WHERE a.lost IS NULL AND p.death=? ORDER BY a.id''', (year,)).fetchall()
    for aid, owner, workshop, leader, dissolved, home, affinity in stranded:
        current = db.execute('SELECT home FROM people WHERE id=? AND death IS NULL',
                             (leader,)).fetchone() if leader else None
        if dissolved is None and current is not None:
            db.execute('UPDATE artifacts SET owner=? WHERE id=?', (leader, aid))
            provenance(db, year, aid, 'bequeathed', leader, current[0])
            continue
        kin = custodian(db, owner, affinity, year)
        if kin:
            db.execute('UPDATE artifacts SET owner=? WHERE id=?', (kin[0], aid))
            provenance(db, year, aid, 'bequeathed', kin[0], kin[1])
        else:
            db.execute('UPDATE artifacts SET owner=NULL,lost=? WHERE id=?', (year, aid))
            provenance(db, year, aid, 'lost', owner, home if home is not None else workshop)
    for aid, owner, home, last_site in db.execute('''SELECT a.id,a.owner,p.home,
            (SELECT x.settlement FROM artifact_provenance x WHERE x.artifact=a.id
                AND x.settlement IS NOT NULL ORDER BY x.year DESC,x.id DESC LIMIT 1)
        FROM artifacts a JOIN people p ON p.id=a.owner
        WHERE a.lost IS NULL AND p.death IS NULL AND p.home IS NOT NULL
        ORDER BY a.id''').fetchall():
        if last_site is not None and last_site != home:
            provenance(db, year, aid, 'relocated', owner, home)


def commission(world, year):
    """Commission.

    Parameters: world, year.
    """
    from mandate_sim.cultivation import artifact_work

    db = world.db
    seed = int(world.meta('seed'))
    workshops = db.execute('''SELECT
        o.id,
        o.home,
        p.id,
        p.root,
        s.qi
    FROM organizations o
        JOIN people p ON p.id=o.leader AND p.home=o.home
        JOIN settlements s ON s.id=o.home
        WHERE o.kind='sect' AND o.dissolved IS NULL AND p.death IS NULL AND p.realm>0
        AND ?-p.birth>=18 AND (o.id+?)%7=0 AND s.shortage=0 AND s.qi>=42
        ORDER BY o.id''', (year, year)).fetchall()
    for sect, home, leader, affinity, qi in workshops:
        smiths = db.execute('''SELECT
            p.id,
            p.comprehension
        FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 18 AND 70
            AND f.profession='artisan' AND NOT EXISTS (
                SELECT 1 FROM illness_episodes e WHERE e.person=p.id AND e.resolved IS NULL
            ) ORDER BY p.comprehension DESC,p.id LIMIT 8''', (home, year)).fetchall()
        if not smiths:
            continue
        repair = db.execute('''SELECT
            a.id,
            a.owner
        FROM artifacts a
            JOIN people p ON p.id=a.owner AND p.home=? AND p.death IS NULL
            WHERE a.patron=? AND a.lost IS NULL AND a.durability<65
            ORDER BY a.durability,a.id LIMIT 1''', (home, sect)).fetchone()
        if not repair and db.execute('SELECT 1 FROM artifacts WHERE patron=? AND lost IS NULL', (sect,)).fetchone():
            continue
        for smith in smiths:
            if artifact_work.commission(db, year, seed, sect, home, leader, affinity, qi, smith, repair):
                break


def spend_materials(db, year, home, ore, tools):
    """Spend materials.

    Parameters: db, year, home, ore, tools.
    """
    changed = db.execute('''UPDATE settlement_economy SET ore=ore-?,tools=tools-?
        WHERE settlement=? AND ore>=? AND tools>=?''', (ore, tools, home, ore, tools)).rowcount
    if changed:
        db.execute('''UPDATE economy_years SET ore=ore-?,tools=tools-?
            WHERE settlement=? AND year=?''', (ore, tools, home, year))
    return bool(changed)


def inspect_person(db, pid):
    """Inspect person.

    Parameters: db, pid.
    """
    for aid, name, quality, durability, stage, resonance in db.execute('''SELECT
        a.id,
        a.name,
        a.quality,
        a.durability,
        g.stage,
        g.resonance
    FROM artifacts a JOIN artifact_growth g ON g.artifact=a.id
            WHERE a.owner=? AND a.lost IS NULL ORDER BY a.quality DESC,a.id''', (pid,)):
        print(f'Artifact #{aid} {name} | {GROWTH_STAGES[stage]} | resonance {resonance}/100 '
              f'| quality {quality} | durability {durability}/100')


def inspect(db, aid=None, page=1):
    """Inspect.

    Parameters: db, aid, page.
    """
    if not 1 <= page <= 1_000_000:
        raise ValueError('Page must be between 1 and 1000000.')
    rows = db.execute('''SELECT
        id,
        name,
        maker,
        patron,
        owner,
        created,
        affinity,
        quality,
        durability,
        lost
    FROM artifacts WHERE (? IS NULL OR id=?) ORDER BY id DESC LIMIT 30 OFFSET ?''',
                      (aid, aid, (page - 1) * 30)).fetchall()
    if not rows:
        print('No matching artifacts.')
    for identity, name, maker, patron, owner, created, affinity, quality, durability, lost in rows:
        print(f'#{identity} {name} | forged {created} by person #{maker} for sect #{patron} '
              f'| affinity {affinity} | quality {quality} | durability {durability}/100' +
              (f' | lost year {lost}' if lost is not None else f' | owner #{owner}'))
        growth = db.execute('SELECT stage,resonance,last_year,certainty FROM artifact_growth WHERE artifact=?',
                            (identity,)).fetchone()
        if growth:
            stage, resonance, last_year, certainty = growth
            print(f'  Refinement | {GROWTH_STAGES[stage]} | resonance {resonance}/100 '
                  f'| last cultivated {last_year} | {certainty}')
        instance = db.execute('''SELECT i.blueprint,i.blueprint_version,i.custodian,i.installed_capacity,
            i.stored_charge,i.binding_state,i.unique_scope,i.destroyed,b.category,b.effect_kind,b.limitation
            FROM artifact_instances i JOIN artifact_blueprints b ON b.id=i.blueprint WHERE i.artifact=?''',
                              (identity,)).fetchone()
        if instance:
            blueprint, version, custodian, capacity, charge, binding, unique, destroyed, category, effect, limit = instance
            print(f'  Design #{blueprint} v{version} | {category}: {effect} | capacity {charge}/{capacity}'
                  f' | custody #{custodian if custodian is not None else "-"} | {binding}'
                  + (f' | unique {unique}' if unique else '') + (f' | destroyed {destroyed}' if destroyed else ''))
            print(f'  Limitation: {limit}')
    if aid is not None:
        material = db.execute('''SELECT
            settlement,
            material,
            year
        FROM artifact_materials WHERE artifact=?''',
                              (aid,)).fetchone()
        if material:
            source, material_name, infused_year = material
            movement = db.execute('''SELECT action FROM beast_material_movements
                WHERE artifact=? AND action IN ('infused','legacy_infusion')''', (aid,)).fetchone()
            certainty = ('reconstructed legacy use' if movement and movement[0] == 'legacy_infusion'
                         else 'dated ledger' if movement else 'movement record missing')
            print(
                f'  Infused with {material_name} from settlement #{source} in {infused_year} ({certainty})')
        for year, action, person, home in db.execute('''SELECT
            year,
            action,
            person,
            settlement
        FROM artifact_provenance WHERE artifact=? ORDER BY year,id''', (aid,)):
            print(f'  Year {year} | {action} | person #{person} | settlement #{home}')
        for slot, material_name, grade, source, installed, removed, condition, source_note in db.execute('''SELECT
            slot,material,grade,source_settlement,installed,removed,condition,provenance
            FROM artifact_components WHERE artifact=? ORDER BY installed,slot''', (identity,)):
            state = f'removed {removed}' if removed is not None else f'condition {condition}/100'
            print(f'  Component {slot}: {material_name} grade {grade} from site #{source} | {state} | {source_note}')
        binding = db.execute('''SELECT owner,bound,severed,compatibility,terms FROM artifact_bindings
            WHERE artifact=? ORDER BY bound DESC LIMIT 1''', (identity,)).fetchone()
        if binding:
            owner, bound, severed, compatibility, terms = binding
            print(f'  Binding: owner #{owner}, compatibility {compatibility}/100, begun {bound}'
                  + (f', severed {severed}' if severed else '') + f' | {terms}')
        spirit = db.execute('SELECT awakened,disposition,memory_limit,status,ended FROM artifact_spirits WHERE artifact=?',
                            (identity,)).fetchone()
        if spirit:
            awakened, disposition, memory, status, ended = spirit
            print(f'  Vessel spirit: {status}, awakened {awakened}, {disposition}, memory limit {memory}'
                  + (f', ended {ended}' if ended else ''))
        for appraiser, appraisal_year, estimate, estimated_capacity, confidence, signature, verified in db.execute('''SELECT
            appraiser,year,claimed_quality,estimated_capacity,confidence,signature_claim,verified
            FROM artifact_appraisals WHERE artifact=? ORDER BY year DESC,id DESC LIMIT 5''', (identity,)):
            claim = f', signature {signature}' if signature else ''
            print(f'  Appraisal {appraisal_year} by #{appraiser}: quality ~{estimate}, capacity ~{estimated_capacity}'
                  f', confidence {confidence}%{claim}' + (' (verified)' if verified else ''))
        for year, owner, home, owner_realm, gain, before, after, stage_before, stage_after in db.execute('''SELECT
            year,
            owner,
            settlement,
            owner_realm,
            resonance_gain,
            resonance_before,
            resonance_after,
            stage_before,
            stage_after
        FROM artifact_growth_history
                WHERE artifact=? ORDER BY year DESC,id DESC LIMIT 20 OFFSET ?''', (aid, (page - 1) * 20)):
            print(f'  Cultivation {year} | owner #{owner} at settlement #{home}, realm {owner_realm} '
                  f'| resonance {before}->{after} '
                  f'(+{gain}) | stage {GROWTH_STAGES[stage_before]}->{GROWTH_STAGES[stage_after]}')
        if db.execute('SELECT 1 FROM artifact_growth_history WHERE artifact=? LIMIT 1 OFFSET ?',
                      (aid, page * 20)).fetchone():
            print(f'More artifact cultivation history on page {page+1}.')
    elif db.execute('SELECT 1 FROM artifacts ORDER BY id DESC LIMIT 1 OFFSET ?',
                    (page * 30,)).fetchone():
        print(f'More artifacts on page {page+1}.')
