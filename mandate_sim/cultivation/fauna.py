"""Habitat populations, named spirit beasts and naturally shed materials."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.cultivation import symbiosis
from mandate_sim.cultivation import beast_disciplines


SCHEMA = """
CREATE TABLE spirit_habitats(
    settlement INTEGER NOT NULL REFERENCES settlements(id), species TEXT NOT NULL,
    population INTEGER NOT NULL CHECK(population>=0), potential INTEGER NOT NULL CHECK(potential>0),
    disturbance INTEGER NOT NULL DEFAULT 0 CHECK(disturbance BETWEEN 0 AND 100),
    PRIMARY KEY(settlement,species)
);
CREATE TABLE habitat_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), species TEXT NOT NULL, year INTEGER NOT NULL,
    population INTEGER NOT NULL, recruits INTEGER NOT NULL, losses INTEGER NOT NULL, collected INTEGER NOT NULL,
    PRIMARY KEY(settlement,species,year), FOREIGN KEY(settlement,species) REFERENCES spirit_habitats(settlement,species)
);
CREATE TABLE spirit_beasts(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, species TEXT NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id), awakened INTEGER NOT NULL,
    strength INTEGER NOT NULL CHECK(strength>0), vitality INTEGER NOT NULL CHECK(vitality>=0),
    last_moved INTEGER, passed INTEGER
);
CREATE INDEX living_beasts_by_town ON spirit_beasts(settlement,id) WHERE passed IS NULL;
CREATE TABLE beast_sightings(
    beast INTEGER NOT NULL REFERENCES spirit_beasts(id), year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id), observer INTEGER REFERENCES people(id),
    kind TEXT NOT NULL, PRIMARY KEY(beast,year,kind)
);
CREATE TABLE beast_materials(
    settlement INTEGER NOT NULL REFERENCES settlements(id), material TEXT NOT NULL,
    stock INTEGER NOT NULL CHECK(stock>=0), PRIMARY KEY(settlement,material)
);
CREATE TABLE artifact_materials(
    artifact INTEGER PRIMARY KEY REFERENCES artifacts(id),
    settlement INTEGER NOT NULL, material TEXT NOT NULL, year INTEGER NOT NULL,
    FOREIGN KEY(settlement,material) REFERENCES beast_materials(settlement,material)
);
-- A mutation is an ecological event, not a free bonus.  It consumes actual
-- shed stock and leaves a named, finite transformed material behind.
CREATE TABLE habitat_mutations(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    species TEXT NOT NULL,
    year INTEGER NOT NULL,
    mutation TEXT NOT NULL,
    trigger_qi INTEGER NOT NULL CHECK(trigger_qi BETWEEN 0 AND 100),
    trigger_disturbance INTEGER NOT NULL CHECK(trigger_disturbance BETWEEN 0 AND 100),
    source_material TEXT NOT NULL,
    source_units INTEGER NOT NULL CHECK(source_units>0),
    result_material TEXT NOT NULL,
    result_units INTEGER NOT NULL CHECK(result_units>0),
    potential_before INTEGER NOT NULL CHECK(potential_before>0),
    potential_after INTEGER NOT NULL CHECK(potential_after>0),
    UNIQUE(settlement,species,year),
    FOREIGN KEY(settlement,species) REFERENCES spirit_habitats(settlement,species),
    FOREIGN KEY(settlement,source_material) REFERENCES beast_materials(settlement,material),
    FOREIGN KEY(settlement,result_material) REFERENCES beast_materials(settlement,material)
);
CREATE INDEX habitat_mutation_history ON habitat_mutations(settlement,species,year DESC,id DESC);
CREATE TABLE habitat_mutation_movements(
    id INTEGER PRIMARY KEY,
    mutation INTEGER NOT NULL REFERENCES habitat_mutations(id),
    settlement INTEGER NOT NULL,
    material TEXT NOT NULL,
    year INTEGER NOT NULL,
    direction TEXT NOT NULL CHECK(direction IN ('consumed','created')),
    units INTEGER NOT NULL CHECK(units>0),
    UNIQUE(mutation,direction),
    FOREIGN KEY(settlement,material) REFERENCES beast_materials(settlement,material)
);
CREATE INDEX habitat_mutation_material_history ON habitat_mutation_movements(settlement,material,year DESC,id DESC);
"""

ECOLOGY_HISTORY_SCHEMA = """
CREATE TABLE habitat_conditions(
    settlement INTEGER NOT NULL,
    species TEXT NOT NULL,
    year INTEGER NOT NULL,
    potential INTEGER NOT NULL CHECK(potential>0),
    disturbance INTEGER NOT NULL CHECK(disturbance BETWEEN 0 AND 100),
    qi INTEGER NOT NULL CHECK(qi BETWEEN 0 AND 100),
    shortage INTEGER NOT NULL CHECK(shortage IN (0,1)),
    residents INTEGER NOT NULL CHECK(residents>=0),
    infrastructure INTEGER NOT NULL CHECK(infrastructure>=0),
    hazard_damage INTEGER NOT NULL CHECK(hazard_damage>=0),
    PRIMARY KEY(settlement,species,year),
    FOREIGN KEY(settlement,species,year) REFERENCES habitat_years(settlement,species,year)
);
CREATE INDEX habitat_condition_history ON habitat_conditions(settlement,species,year DESC);
"""

HABITAT_INPUT_SCHEMA = """
CREATE TABLE habitat_disturbance_inputs(
    settlement INTEGER NOT NULL, species TEXT NOT NULL, year INTEGER NOT NULL,
    before_disturbance INTEGER NOT NULL CHECK(before_disturbance BETWEEN 0 AND 100),
    PRIMARY KEY(settlement,species,year),
    FOREIGN KEY(settlement,species,year) REFERENCES habitat_conditions(settlement,species,year)
);
"""

INTERACTION_HISTORY_SCHEMA = """
CREATE TABLE habitat_interaction_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    interaction_count INTEGER NOT NULL CHECK(interaction_count>=0),
    PRIMARY KEY(settlement,year)
);
CREATE INDEX habitat_interaction_year_history ON habitat_interaction_years(settlement,year DESC);
CREATE TABLE habitat_interactions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL,
    year INTEGER NOT NULL,
    species TEXT NOT NULL,
    other_species TEXT NOT NULL,
    relationship TEXT NOT NULL CHECK(relationship IN ('competition','predation')),
    species_population INTEGER NOT NULL CHECK(species_population>=0),
    species_potential INTEGER NOT NULL CHECK(species_potential>0),
    other_population INTEGER NOT NULL CHECK(other_population>=0),
    other_potential INTEGER NOT NULL CHECK(other_potential>0),
    relationship_weight INTEGER NOT NULL CHECK(relationship_weight BETWEEN 1 AND 100),
    pressure INTEGER NOT NULL CHECK(pressure BETWEEN 0 AND 100),
    recruitment_effect INTEGER NOT NULL,
    loss_effect INTEGER NOT NULL,
    UNIQUE(settlement,year,species,other_species,relationship),
    CHECK(species<>other_species),
    FOREIGN KEY(settlement,species,year) REFERENCES habitat_years(settlement,species,year),
    FOREIGN KEY(settlement,other_species,year) REFERENCES habitat_years(settlement,species,year)
);
CREATE INDEX habitat_interaction_timeline ON habitat_interactions(settlement,year DESC,id);
CREATE INDEX habitat_interaction_subject_year ON habitat_interactions(settlement,species,year,relationship);
"""

MATERIAL_LEDGER_SCHEMA = """
CREATE TABLE beast_material_openings(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    material TEXT NOT NULL,
    baseline_year INTEGER NOT NULL,
    stock INTEGER NOT NULL CHECK(stock>=0),
    certainty TEXT NOT NULL CHECK(certainty IN ('observed','reconstructed')),
    PRIMARY KEY(settlement,material)
);
CREATE TABLE beast_material_movements(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL,
    material TEXT NOT NULL,
    year INTEGER NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('shed','overflow','infused','legacy_infusion')),
    units INTEGER NOT NULL CHECK(units>0),
    species TEXT,
    habitat_year INTEGER,
    artifact INTEGER REFERENCES artifacts(id),
    CHECK((action IN ('shed','overflow') AND species IS NOT NULL AND habitat_year IS NOT NULL
           AND artifact IS NULL) OR
          (action IN ('infused','legacy_infusion') AND species IS NULL AND habitat_year IS NULL
           AND artifact IS NOT NULL)),
    FOREIGN KEY(settlement,material) REFERENCES beast_materials(settlement,material),
    FOREIGN KEY(settlement,species,habitat_year) REFERENCES habitat_years(settlement,species,year)
);
CREATE INDEX beast_material_movement_history ON beast_material_movements(settlement,material,year DESC,id DESC);
CREATE UNIQUE INDEX beast_material_shed_once ON beast_material_movements(settlement,material,habitat_year,action)
    WHERE action IN ('shed','overflow');
CREATE UNIQUE INDEX beast_material_infused_once ON beast_material_movements(artifact)
    WHERE action IN ('infused','legacy_infusion');
"""

HABITAT_MIGRATION_SCHEMA = """
CREATE TABLE habitat_migrations(
    id INTEGER PRIMARY KEY,
    species TEXT NOT NULL,
    year INTEGER NOT NULL,
    source INTEGER NOT NULL REFERENCES settlements(id),
    destination INTEGER NOT NULL REFERENCES settlements(id),
    units INTEGER NOT NULL CHECK(units>0),
    source_disturbance INTEGER NOT NULL CHECK(source_disturbance BETWEEN 0 AND 100),
    destination_disturbance INTEGER NOT NULL CHECK(destination_disturbance BETWEEN 0 AND 100),
    source_before INTEGER NOT NULL CHECK(source_before>=units),
    source_after INTEGER NOT NULL CHECK(source_after=source_before-units),
    destination_before INTEGER NOT NULL CHECK(destination_before>=0),
    destination_after INTEGER NOT NULL CHECK(destination_after=destination_before+units),
    CHECK(source<>destination),
    CHECK(source_disturbance>=destination_disturbance+20),
    UNIQUE(species,year,source),
    UNIQUE(species,year,destination),
    FOREIGN KEY(source,species,year) REFERENCES habitat_conditions(settlement,species,year),
    FOREIGN KEY(destination,species,year) REFERENCES habitat_conditions(settlement,species,year)
);
CREATE INDEX habitat_migration_timeline ON habitat_migrations(species,year DESC,id);
CREATE INDEX habitat_migration_source_history ON habitat_migrations(source,year DESC,id);
CREATE INDEX habitat_migration_destination_history ON habitat_migrations(destination,year DESC,id);
CREATE INDEX habitat_migration_species_source ON habitat_migrations(species,source,year);
CREATE INDEX habitat_migration_species_destination ON habitat_migrations(species,destination,year);
"""

BEAST_CULTIVATION_SCHEMA = """
CREATE TABLE spirit_beast_training(
    beast INTEGER PRIMARY KEY REFERENCES spirit_beasts(id),
    stage INTEGER NOT NULL CHECK(stage BETWEEN 0 AND 3),
    qi_progress INTEGER NOT NULL CHECK(qi_progress BETWEEN 0 AND 999),
    last_year INTEGER NOT NULL,
    certainty TEXT NOT NULL CHECK(certainty IN ('observed','reconstructed'))
);
CREATE TABLE beast_training_years(
    id INTEGER PRIMARY KEY,
    beast INTEGER NOT NULL REFERENCES spirit_beasts(id),
    year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    qi INTEGER NOT NULL CHECK(qi BETWEEN 0 AND 100),
    disturbance INTEGER NOT NULL CHECK(disturbance BETWEEN 0 AND 100),
    qi_gain INTEGER NOT NULL CHECK(qi_gain>=0),
    progress_before INTEGER NOT NULL CHECK(progress_before BETWEEN 0 AND 999),
    progress_after INTEGER NOT NULL CHECK(progress_after BETWEEN 0 AND 999),
    stage_before INTEGER NOT NULL CHECK(stage_before BETWEEN 0 AND 3),
    stage_after INTEGER NOT NULL CHECK(stage_after BETWEEN stage_before AND 3),
    UNIQUE(beast,year)
);
CREATE INDEX beast_training_history ON beast_training_years(beast,year DESC,id);
CREATE INDEX beast_training_site_history ON beast_training_years(settlement,year DESC,id);
CREATE INDEX beast_training_stage ON spirit_beast_training(stage,beast);
"""


@dataclass(frozen=True)
class Species:
    """Species data and behavior."""
    name: str
    habitat: tuple
    qi: int
    reproduction: int
    material: str
    phases: tuple


SPECIES = (
    Species('Jade Stag', ('forest', 'grassland'), 44, 14,
            'shed jade antler', ('Dappled', 'Moss-Crowned', 'Green')),
    Species('Cloud Crane', ('wetland', 'river valley'), 49, 18,
            'cloud feather', ('White', 'Moonlit', 'Longwing')),
    Species('Glass Lynx', ('highland', 'forest'), 61, 9,
            'silver whisker', ('Pale', 'Glimmer', 'Quiet')),
    Species('Amber Carp', ('river valley', 'wetland'), 42,
            21, 'amber scale', ('Golden', 'Redfin', 'River')),
)
BEAST_STAGES = ('awakened', 'spirit core', 'soul transformation', 'ancient spirit')
MUTATION_FORMS = ('jade-blooded', 'moon-veined', 'storm-touched', 'ancient-boned')

# Directed pair definitions are intentionally small and legible. They describe
# persistent ecological relationships rather than per-year random encounters.
INTERACTIONS = (
    ('Glass Lynx', 'Jade Stag', 'predation', 24),
    ('Cloud Crane', 'Amber Carp', 'predation', 14),
    ('Cloud Crane', 'Amber Carp', 'competition', 18),
)


def register(db, sid, terrain, qi, capacity):
    """Register.

    Parameters: db, sid, terrain, qi, capacity.
    """
    for species in SPECIES:
        if terrain not in species.habitat or qi + 10 < species.qi:
            continue
        habitat = max(4, min(240, capacity // 25 + qi // 5))
        db.execute('INSERT INTO spirit_habitats VALUES(?,?,?,?,0)',
                   (sid, species.name, habitat // 2, habitat))
        db.execute('INSERT INTO beast_materials VALUES(?,?,0)', (sid, species.material))


def install(world):
    """Install.

    Parameters: world.
    """
    for values in world.db.execute('SELECT id,terrain,qi,capacity FROM settlements ORDER BY id').fetchall():
        register(world.db, *values)


def grow(world, year):
    """Grow.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    species_by_name = {species.name: species for species in SPECIES}
    rows = db.execute('''SELECT h.settlement,h.species,h.population,h.potential,h.disturbance,
        s.qi,s.shortage,s.population,e.infrastructure,coalesce(c.damage,0),f.pollution
        FROM spirit_habitats h JOIN settlements s ON s.id=h.settlement
        JOIN settlement_economy e ON e.settlement=h.settlement
        JOIN field_sources f ON f.site=h.settlement
        LEFT JOIN climate_years c ON c.settlement=s.id AND c.year=?
        ORDER BY h.settlement,h.species''', (year,)).fetchall()
    populations = {(sid, kind): (population, potential) for
                   sid, kind, population, potential, *_ in rows}
    effects = {}
    interaction_records = []
    for sid in sorted({row[0] for row in rows}):
        for first, second, relationship, weight in INTERACTIONS:
            if (sid, first) not in populations or (sid, second) not in populations:
                continue
            first_pop, first_cap = populations[(sid, first)]
            second_pop, second_cap = populations[(sid, second)]
            if relationship == 'predation':
                predator_density = min(100, first_pop * 100 // max(1, first_cap))
                prey_density = min(100, second_pop * 100 // max(1, second_cap))
                pressure = min(100, predator_density * weight // 100)
                prey_loss = max(0, min(8, predator_density * weight // 100))
                predator_gain = max(0, min(3, prey_density * weight // 100))
                effects[(sid, second)] = (effects.get((sid, second), (0, 0))[0] - prey_loss,
                                          effects.get((sid, second), (0, 0))[1] + prey_loss)
                effects[(sid, first)] = (effects.get((sid, first), (0, 0))[0] + predator_gain,
                                         effects.get((sid, first), (0, 0))[1])
                interaction_records.append((sid, year, second, first, 'predation',
                                            second_pop, second_cap, first_pop, first_cap, weight, pressure, -prey_loss, prey_loss))
                interaction_records.append((sid, year, first, second, 'predation',
                                            first_pop, first_cap, second_pop, second_cap,
                                            weight, min(100, prey_density * weight // 100), predator_gain, 0))
            else:
                for subject, other, other_pop, other_cap in (
                        (first, second, second_pop, second_cap), (second, first, first_pop, first_cap)):
                    pressure = min(100, other_pop * 100 // max(1, other_cap))
                    penalty = max(0, min(7, pressure * weight // 100))
                    old = effects.get((sid, subject), (0, 0))
                    effects[(sid, subject)] = (old[0] - penalty, old[1])
                    subject_population, subject_potential = populations[(sid, subject)]
                    interaction_records.append((sid, year, subject, other, 'competition',
                                                subject_population, subject_potential, other_pop, other_cap, weight, pressure, -penalty, 0))
    for sid, kind, population, potential, disturbance, qi, shortage, people, works, damage, pollution in rows:
        shape = species_by_name[kind]
        rng = rng_for(seed, 'habitat', sid, kind, year)
        before_disturbance=disturbance
        disturbance = max(0, min(100, disturbance - 4 + works // 18 + damage * 2 + pollution // 20 +
                                 min(8, people // 250) + int(shortage > 0)))
        ceiling = max(3, potential * (110 - disturbance) // 100)
        recruit_effect, loss_effect = effects.get((sid, kind), (0, 0))
        recruits = min(max(0, ceiling - population), max(0, population * shape.reproduction // 100 +
                                                         rng.randrange(3) + recruit_effect))
        recruits += symbiosis.recruitment(db, year, sid, kind,
                                          max(0, ceiling - population - recruits))
        losses = min(population + recruits, population *
                     (4 + disturbance // 8 + damage) // 100 + loss_effect)
        living = population + recruits - losses
        gathered = min(10, living // 13, max(0, people // 45))
        db.execute('UPDATE spirit_habitats SET population=?,disturbance=? WHERE settlement=? AND species=?',
                   (living, disturbance, sid, kind))
        prior = db.execute('SELECT stock FROM beast_materials WHERE settlement=? AND material=?',
                           (sid, shape.material)).fetchone()[0]
        ensure_material_opening(db, sid, shape.material, year, prior)
        stocked = min(200, prior + gathered)
        stored = stocked - prior
        overflow = gathered - stored
        db.execute('UPDATE beast_materials SET stock=? WHERE settlement=? AND material=?',
                   (stocked, sid, shape.material))
        db.execute('INSERT INTO habitat_years VALUES(?,?,?,?,?,?,?)',
                   (sid, kind, year, living, recruits, losses, gathered))
        db.execute('''INSERT INTO habitat_conditions(settlement,species,year,potential,disturbance,
            qi,shortage,residents,infrastructure,hazard_damage,pollution,pollution_known,condition_model)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,1,1)''',
                   (sid, kind, year, potential, disturbance, qi, int(shortage > 0), people, works, damage, pollution))
        db.execute('INSERT INTO habitat_disturbance_inputs VALUES(?,?,?,?)',(sid,kind,year,before_disturbance))
        if stored:
            db.execute('''INSERT INTO beast_material_movements
                (settlement,material,year,action,units,species,habitat_year)
                VALUES(?,?,?,'shed',?,?,?)''', (sid, shape.material, year, stored, kind, year))
        if overflow:
            db.execute('''INSERT INTO beast_material_movements
                (settlement,material,year,action,units,species,habitat_year)
                VALUES(?,?,?,'overflow',?,?,?)''', (sid, shape.material, year, overflow, kind, year))
        if living >= 9 and qi >= shape.qi and rng.randrange(850) < living // 12:
            awaken(db, year, sid, qi, shape, rng)
        mutate_habitat(db, year, seed, sid, shape, qi, disturbance, living, potential)
    db.executemany('''INSERT INTO habitat_interactions
        (settlement,year,species,other_species,relationship,species_population,species_potential,
         other_population,other_potential,relationship_weight,pressure,recruitment_effect,loss_effect)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''', interaction_records)
    counts = {sid: 0 for sid in {row[0] for row in rows}}
    for interaction in interaction_records:
        counts[interaction[0]] += 1
    db.executemany('INSERT INTO habitat_interaction_years VALUES(?,?,?)',
                   ((sid, year, count) for sid, count in sorted(counts.items())))


def mutate_habitat(db, year, seed, sid, shape, qi, disturbance, living, potential):
    """Perform at most one deterministic habitat mutation for a species-year.

    Mutation is deliberately rare and only possible where a habitat has both a
    substantial living population and previously gathered physical material.
    The input is removed first, then one transformed unit is created; an
    ecological potential cost prevents repeatedly extracting an unlimited
    lineage benefit from the same site.
    """
    if (not _has_table(db, 'habitat_mutations') or
            living < 12 or qi < shape.qi + 12 or disturbance > 48 or
            db.execute('SELECT 1 FROM habitat_mutations WHERE settlement=? AND species=? AND year=?',
                       (sid, shape.name, year)).fetchone()):
        return
    stock_row = db.execute('SELECT stock FROM beast_materials WHERE settlement=? AND material=?',
                           (sid, shape.material)).fetchone()
    available = stock_row[0] if stock_row else 0
    required = 2 + (1 if qi >= 80 else 0)
    if available < required or potential <= 4:
        return
    rng = rng_for(seed, 'habitat-mutation', sid, shape.name, year)
    # The roll is keyed only to this actual candidate event; inspection never
    # samples randomness and a failed roll consumes no resource.
    chance = min(9, 1 + (qi - shape.qi) // 10 + living // 45)
    if rng.randrange(100) >= chance:
        return
    mutation = MUTATION_FORMS[rng.randrange(len(MUTATION_FORMS))]
    result_material = f'{mutation} {shape.material}'
    resulting = 1 + int(qi >= 88 and rng.randrange(3) == 0)
    potential_after = max(3, potential - 1)
    db.execute('INSERT OR IGNORE INTO beast_materials(settlement,material,stock) VALUES(?,?,0)',
               (sid, result_material))
    result_opening = db.execute('SELECT stock FROM beast_materials WHERE settlement=? AND material=?',
                               (sid,result_material)).fetchone()[0]
    ensure_material_opening(db,sid,result_material,year,result_opening)
    db.execute('UPDATE beast_materials SET stock=stock-? WHERE settlement=? AND material=? AND stock>=?',
               (required, sid, shape.material, required))
    # The guarded decrement is intentionally paired with the preflight query:
    # no output is created if another annual system consumed the material.
    changed = db.execute('SELECT changes()').fetchone()[0]
    if not changed:
        return
    db.execute('UPDATE beast_materials SET stock=stock+? WHERE settlement=? AND material=?',
               (resulting, sid, result_material))
    db.execute('UPDATE spirit_habitats SET potential=? WHERE settlement=? AND species=?',
               (potential_after, sid, shape.name))
    mid = db.execute('''INSERT INTO habitat_mutations
        (settlement,species,year,mutation,trigger_qi,trigger_disturbance,source_material,source_units,
         result_material,result_units,potential_before,potential_after)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
        (sid, shape.name, year, mutation, qi, disturbance, shape.material, required,
         result_material, resulting, potential, potential_after)).lastrowid
    db.executemany('''INSERT INTO habitat_mutation_movements
        (mutation,settlement,material,year,direction,units) VALUES(?,?,?,?,?,?)''',
        ((mid, sid, shape.material, year, 'consumed', required),
         (mid, sid, result_material, year, 'created', resulting)))
    record(db, year, 'habitat_mutation', None,
           f'{shape.name} habitat at settlement #{sid} became {mutation}; '
           f'{required} {shape.material} transformed into {resulting} {result_material}')


def _has_table(db, name):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def awaken(db, year, sid, qi, shape, rng):
    """Awaken.

    Parameters: db, year, sid, qi, shape, rng.
    """
    if db.execute('''SELECT 1 FROM spirit_beasts WHERE settlement=? AND species=? AND passed IS NULL''',
                  (sid, shape.name)).fetchone():
        return
    strength = 20 + qi // 3 + rng.randrange(18)
    name = f'{rng.choice(shape.phases)} {shape.name}'
    bid = db.execute('''INSERT INTO spirit_beasts(name,species,settlement,awakened,strength,vitality)
        VALUES(?,?,?,?,?,?)''', (name, shape.name, sid, year, strength, 55 + rng.randrange(52))).lastrowid
    sighting(db, year, bid, sid, 'awakened')
    db.execute("INSERT INTO spirit_beast_training VALUES(?,0,0,?,'observed')", (bid, year))
    record(db, year, 'beast_awakened', None, f'{name} #{bid} awakened in settlement #{sid}')


def sighting(db, year, bid, sid, kind):
    """Sighting.

    Parameters: db, year, bid, sid, kind.
    """
    observer = db.execute('''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
        WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=15 AND f.profession IN ('healer','scribe','farmer')
        ORDER BY p.comprehension DESC,p.id LIMIT 1''', (sid, year)).fetchone()
    db.execute('INSERT OR IGNORE INTO beast_sightings VALUES(?,?,?,?,?)',
               (bid, year, sid, observer[0] if observer else None, kind))


def wander(world, year):
    """Wander.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    for bid, name, species, sid, vitality, awakened, qi, x, y, stage in db.execute('''SELECT
        b.id,
        b.name,
        b.species,
        b.settlement,
        b.vitality,
        b.awakened,
        s.qi,
        s.x,
        s.y,
        g.stage
    FROM spirit_beasts b
        JOIN settlements s ON s.id=b.settlement JOIN spirit_beast_training g ON g.beast=b.id
        WHERE b.passed IS NULL ORDER BY b.id''').fetchall():
        rng = rng_for(seed, 'beast-wander', bid, year)
        habitat = db.execute('''SELECT disturbance FROM spirit_habitats WHERE settlement=? AND species=?''',
                             (sid, species)).fetchone()
        disruption = habitat[0] if habitat else 35
        longevity = 28 + stage * 15
        stamina = max(0, vitality - (1 + disruption // 22 +
                      max(0, year - awakened - longevity) // 15))
        if stamina == 0:
            db.execute('UPDATE spirit_beasts SET vitality=0,passed=? WHERE id=?', (year, bid))
            sighting(db, year, bid, sid, 'passed')
            record(db, year, 'beast_passed', None, f'{name} #{bid} passed in settlement #{sid}')
            continue
        destination = None
        if rng.randrange(40) < 5 + disruption // 8:
            destination = db.execute('''SELECT
                t.id,
                t.qi,
                h.disturbance
            FROM settlements t JOIN spirit_habitats h ON h.settlement=t.id
                WHERE abs(t.x-?)+abs(t.y-?)=1 AND h.species=? AND h.disturbance<?
                ORDER BY t.qi-h.disturbance DESC,t.id LIMIT 1''', (x, y, species, disruption + 10)).fetchone()
        if destination and destination[1] >= qi - 10:
            db.execute('UPDATE spirit_beasts SET settlement=?,vitality=?,last_moved=? WHERE id=?',
                       (destination[0], stamina, year, bid))
            sighting(db, year, bid, destination[0], 'migrated')
            record(db, year, 'beast_migrated', None,
                   f'{name} #{bid} moved from settlement #{sid} to #{destination[0]}')
            train_beast(db, year, bid, destination[0], destination[1], destination[2], species)
        else:
            db.execute('UPDATE spirit_beasts SET vitality=?,strength=strength+? WHERE id=?',
                       (stamina, int(qi >= 65 and year % 4 == 0), bid))
            train_beast(db, year, bid, sid, qi, disruption, species)


def train_beast(db, year, bid, sid, qi, disturbance, species):
    """Train beast.

    Parameters: db, year, bid, sid, qi, disturbance, species.
    """
    growth = db.execute(
        'SELECT stage,qi_progress FROM spirit_beast_training WHERE beast=?', (bid,)).fetchone()
    if growth is None:
        return
    stage_before, progress_before = growth
    required = next((item.qi for item in SPECIES if item.name == species), 100)
    gain = max(0, 1 + (qi - required) // 6 - disturbance // 25) if qi >= required else 0
    progress_after = min(999, progress_before + gain)
    stage_after = stage_before
    threshold = 40 + stage_before * 30
    if stage_before < 3 and progress_after >= threshold:
        progress_after -= threshold
        stage_after += 1
    db.execute('''UPDATE spirit_beast_training SET stage=?,qi_progress=?,last_year=?,certainty='observed'
        WHERE beast=?''', (stage_after, progress_after, year, bid))
    db.execute('''INSERT INTO beast_training_years
        (beast,year,settlement,qi,disturbance,qi_gain,progress_before,progress_after,stage_before,stage_after)
        VALUES(?,?,?,?,?,?,?,?,?,?)''',
               (bid, year, sid, qi, disturbance, gain, progress_before, progress_after, stage_before, stage_after))
    if stage_after > stage_before:
        db.execute('UPDATE spirit_beasts SET strength=strength+?,vitality=vitality+? WHERE id=?',
                   (8 * stage_after, 12 * stage_after, bid))
        sighting(db, year, bid, sid, 'advanced')
        ev = record(db, year, 'beast_advanced', None,
                    f'{species} #{bid} advanced to {BEAST_STAGES[stage_after]} at settlement #{sid}')
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'").fetchone():
            from mandate_sim.society import news
            news.add_notice(db, year, sid, 'discovery',
                            f'{species} #{bid} advanced to {BEAST_STAGES[stage_after]} at settlement #{sid}',
                            event=ev, lifetime=6)
    beast_disciplines.practice(db, year, bid, sid, species, stage_after, qi, disturbance)


def migrate_habitats(world, year):
    """Move small wild populations between adjacent, recorded habitats under stress."""
    db = world.db
    rows = db.execute('''SELECT
        h.settlement,
        h.species,
        h.population,
        c.potential,
        c.disturbance,
        c.qi,
        s.x,
        s.y
    FROM spirit_habitats h JOIN habitat_conditions c
              ON c.settlement=h.settlement AND c.species=h.species AND c.year=?
            JOIN settlements s ON s.id=h.settlement
            WHERE h.population>=20 AND c.disturbance>=45
            ORDER BY c.disturbance DESC,h.population DESC,h.settlement,h.species''', (year,)).fetchall()
    habitats = {}
    positions = {}
    for site, species, population, potential, disturbance, qi, x, y in db.execute('''SELECT
        h.settlement,
        h.species,
        h.population,
        c.potential,
        c.disturbance,
        c.qi,
        s.x,
        s.y
    FROM spirit_habitats h
            JOIN habitat_conditions c ON c.settlement=h.settlement AND c.species=h.species AND c.year=?
            JOIN settlements s ON s.id=h.settlement ORDER BY h.species,h.settlement''', (year,)):
        habitat = {'population': population, 'potential': potential,
                   'disturbance': disturbance, 'qi': qi, 'x': x, 'y': y}
        habitats[(site, species)] = habitat
        positions.setdefault((species, x, y), []).append((site, habitat))
    paired = set()
    for source, species, _, _, _, _, sx, sy in rows:
        source_key = (source, species)
        if source_key in paired:
            continue
        origin = habitats[source_key]
        source_before = origin['population']
        candidates = []
        for dx, dy in ((-1, 0), (0, -1), (0, 1), (1, 0)):
            for site, target in positions.get((species, sx + dx, sy + dy), ()):
                if (site, species) in paired:
                    continue
                if origin['disturbance'] < target['disturbance'] + 20:
                    continue
                ceiling = max(3, target['potential'] * (110 - target['disturbance']) // 100)
                headroom = max(0, ceiling - target['population'])
                if headroom:
                    candidates.append(
                        (target['disturbance'], -target['qi'], -headroom, site, target, headroom))
        if not candidates:
            continue
        candidates.sort(key=lambda item: item[:4])
        _, _, _, destination, target, headroom = candidates[0]
        units = min(max(1, source_before * (origin['disturbance'] - target['disturbance']) // 100),
                    max(1, source_before // 10), source_before - 10, headroom)
        if units <= 0:
            continue
        source_after = source_before - units
        destination_before = target['population']
        destination_after = destination_before + units
        db.execute('UPDATE spirit_habitats SET population=? WHERE settlement=? AND species=?',
                   (source_after, source, species))
        db.execute('UPDATE spirit_habitats SET population=? WHERE settlement=? AND species=?',
                   (destination_after, destination, species))
        db.execute('UPDATE habitat_years SET population=? WHERE settlement=? AND species=? AND year=?',
                   (source_after, source, species, year))
        db.execute('UPDATE habitat_years SET population=? WHERE settlement=? AND species=? AND year=?',
                   (destination_after, destination, species, year))
        db.execute('''INSERT INTO habitat_migrations(species,year,source,destination,units,
            source_disturbance,destination_disturbance,source_before,source_after,
            destination_before,destination_after) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                   (species, year, source, destination, units, origin['disturbance'], target['disturbance'],
                    source_before, source_after, destination_before, destination_after))
        ev = record(db, year, 'wildlife_migrated', None,
                    f'{units} {species} relocated from settlement #{source} to #{destination} under habitat disturbance')
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'").fetchone():
            from mandate_sim.society import news
            news.add_notice(db, year, source, 'hazard',
                            f'{units} {species} fled settlement #{source} due to habitat disturbance',
                            event=ev, lifetime=5)
            news.add_notice(db, year, destination, 'discovery',
                            f'{units} {species} arrived near settlement #{destination} from #{source}',
                            event=None, lifetime=5)
        origin['population'] = source_after
        target['population'] = destination_after
        paired.add(source_key)
        paired.add((destination, species))


def inspect(db, sid, page=1):
    """Inspect.

    Parameters: db, sid, page.
    """
    if not 1 <= page <= 1_000_000:
        raise ValueError('Page must be between 1 and 1000000.')
    for species, living, potential, disturbance in db.execute('''SELECT
        species,
        population,
        potential,
        disturbance
    FROM spirit_habitats WHERE settlement=? ORDER BY species''', (sid,)):
        print(f'{species} | population {living}/{potential} | disturbance {disturbance}')
    for bid, name, strength, vitality, year, stage, progress, certainty in db.execute('''SELECT
        b.id,
        b.name,
        b.strength,
        b.vitality,
        b.awakened,
        g.stage,
        g.qi_progress,
        g.certainty
    FROM spirit_beasts b
        JOIN spirit_beast_training g ON g.beast=b.id
        WHERE b.settlement=? AND b.passed IS NULL ORDER BY b.id''', (sid,)):
        threshold = 40 + stage * 30 if stage < 3 else None
        progress_text = f'qi progress {progress}/{threshold}' if threshold else f'qi progress {progress} (max stage)'
        print(f'Beast #{bid} {name} | awakened {year} | {BEAST_STAGES[stage]} | {progress_text} ({certainty}) '
              f'| vitality {vitality} | strength {strength}')
    for material, stock in db.execute('SELECT material,stock FROM beast_materials WHERE settlement=? ORDER BY material',
                                      (sid,)):
        opening = db.execute('''SELECT
            baseline_year,
            stock,
            certainty
        FROM beast_material_openings
            WHERE settlement=? AND material=?''', (sid, material)).fetchone()
        if opening:
            print(
                f'{material} | stock {stock} | baseline {opening[1]} in {opening[0]} ({opening[2]})')
        else:
            print(f'{material} | stock {stock} | no material-use baseline recorded yet')
    for year, material, action, units, species, artifact in db.execute('''SELECT
        year,
        material,
        action,
        units,
        species,
        artifact
    FROM beast_material_movements h
        WHERE h.settlement=? ORDER BY h.year DESC,h.id DESC LIMIT 16 OFFSET ?''',
                                                                       (sid, (page - 1) * 15)).fetchall()[:15]:
        source = f'{species} habitat' if species else f'artifact #{artifact}'
        print(f'  Material ledger | {year} | {action} {material} x{units} | {source}')
    if db.execute('''SELECT 1 FROM beast_material_movements WHERE settlement=?
        ORDER BY year DESC,id DESC LIMIT 1 OFFSET ?''', (sid, page * 15)).fetchone():
        print(f'More material ledger entries on page {page+1}.')
    mutations = (db.execute('''SELECT
        year,species,mutation,source_material,source_units,result_material,result_units,
        potential_before,potential_after
        FROM habitat_mutations WHERE settlement=? ORDER BY year DESC,id DESC LIMIT 16 OFFSET ?''',
                           (sid, (page - 1) * 15)).fetchall()[:15]
                 if _has_table(db, 'habitat_mutations') else ())
    for year, species, mutation, source, spent, result, made, before, after in mutations:
        print(f'  Habitat mutation | {year} | {species} {mutation} | '
              f'consumed {source} x{spent}, created {result} x{made} | potential {before}->{after}')
    if _has_table(db, 'habitat_mutations') and db.execute('''SELECT 1 FROM habitat_mutations WHERE settlement=?
        ORDER BY year DESC,id DESC LIMIT 1 OFFSET ?''', (sid, page * 15)).fetchone():
        print(f'More habitat mutations on page {page+1}.')
    for year, species, source, destination, units, source_after, destination_after in db.execute('''SELECT
        year,
        species,
        source,
        destination,
        units,
        source_after,
        destination_after
    FROM habitat_migrations WHERE source=? OR destination=?
        ORDER BY year DESC,id DESC LIMIT 16 OFFSET ?''', (sid, sid, (page - 1) * 15)).fetchall()[:15]:
        direction = 'out' if source == sid else 'in'
        other = destination if source == sid else source
        print(f'  Wild migration | {year} | {species} | {direction} {units} to/from settlement #{other} '
              f'| source population {source_after}, destination population {destination_after}')
    if db.execute('''SELECT 1 FROM habitat_migrations WHERE source=? OR destination=?
        ORDER BY year DESC,id DESC LIMIT 1 OFFSET ?''', (sid, sid, page * 15)).fetchone():
        print(f'More migration records on page {page+1}.')
    for year, bid, species, qi, disturbance, gain, before, after, stage_before, stage_after in db.execute('''SELECT
        year,
        beast,
        b.name,
        qi,
        disturbance,
        qi_gain,
        progress_before,
        progress_after,
        stage_before,
        stage_after
    FROM beast_training_years h JOIN spirit_beasts b ON b.id=h.beast
        WHERE h.settlement=? ORDER BY h.year DESC,h.id DESC LIMIT 16 OFFSET ?''', (sid, (page - 1) * 15)).fetchall()[:15]:
        print(f'  Beast cultivation | {year} | #{bid} {species} | local qi {qi}, disturbance {disturbance} '
              f'| qi gain {gain} | progress {before}->{after} '
              f'| {BEAST_STAGES[stage_before]}->{BEAST_STAGES[stage_after]}')
    if db.execute('SELECT 1 FROM beast_training_years WHERE settlement=? '
                  'ORDER BY year DESC,id DESC LIMIT 1 OFFSET ?', (sid, page * 15)).fetchone():
        print(f'More beast cultivation records on page {page+1}.')
    interactions = db.execute('''SELECT
        year,
        species,
        other_species,
        relationship,
        species_population,
        other_population,
        pressure,
        recruitment_effect,
        loss_effect
    FROM habitat_interactions WHERE settlement=? ORDER BY year DESC,id DESC LIMIT 16 OFFSET ?''',
                              (sid, (page - 1) * 15)).fetchall()
    for year, species, other, relationship, local_pop, other_pop, pressure, recruitment, loss in interactions[:15]:
        print(f'  Species interaction | {year} | {species} / {other} ({relationship}) '
              f'| populations {local_pop}/{other_pop} | pressure {pressure} '
              f'| recruitment {recruitment:+d}, losses {loss:+d}')
    if len(interactions) > 15:
        print(f'More species interaction records on page {page+1}.')
    rows = db.execute('''SELECT h.species,h.year,h.population,h.recruits,h.losses,h.collected,
            c.potential,c.disturbance,c.qi,c.shortage,c.infrastructure,c.hazard_damage,c.pollution,c.pollution_known,
            CASE WHEN EXISTS(SELECT 1 FROM habitat_interaction_years iy
                WHERE iy.settlement=h.settlement AND iy.year=h.year) THEN 1 ELSE 0 END
        FROM habitat_years h LEFT JOIN habitat_conditions c
          ON c.settlement=h.settlement AND c.species=h.species AND c.year=h.year
        WHERE h.settlement=? ORDER BY h.year DESC,h.species LIMIT 16 OFFSET ?''',
                      (sid, (page - 1) * 15)).fetchall()
    if not rows:
        print('No annual habitat records on this page.')
    for species, year, population, recruits, losses, collected, potential, disturbance, qi, shortage, infrastructure, damage, pollution, pollution_known, interaction_known in rows[:15]:
        snapshot = 'condition snapshot unavailable' if potential is None else (
            f'potential {potential}, disturbance {disturbance}, qi {qi}, shortage {shortage}, '
            f'infrastructure {infrastructure}, hazard damage {damage}, ' +
            (f'pollution {pollution}' if pollution_known else 'pollution unknown in legacy snapshot'))
        interactions = 'interaction records available' if interaction_known else 'interaction history unavailable in legacy snapshot'
        print(f'Year {year} | {species} population {population} | recruits {recruits}, losses {losses}, '
              f'shed material {collected} | {snapshot} | {interactions}')
    if len(rows) > 15:
        print(f'More annual habitat records on page {page+1}.')


def infuse(db, artifact, sid, year):
    """Infuse.

    Parameters: db, artifact, sid, year.
    """
    material = db.execute('''SELECT material FROM beast_materials WHERE settlement=? AND stock>0
        ORDER BY stock DESC,material LIMIT 1''', (sid,)).fetchone()
    if material is None:
        return
    stock = db.execute('SELECT stock FROM beast_materials WHERE settlement=? AND material=?',
                       (sid, material[0])).fetchone()[0]
    ensure_material_opening(db, sid, material[0], year, stock)
    if not db.execute('UPDATE beast_materials SET stock=stock-1 WHERE settlement=? AND material=? AND stock>0',
                      (sid, material[0])).rowcount:
        return
    db.execute('INSERT INTO artifact_materials VALUES(?,?,?,?)', (artifact, sid, material[0], year))
    db.execute('''INSERT INTO beast_material_movements
        (settlement,material,year,action,units,artifact) VALUES(?,?,?,'infused',1,?)''',
               (sid, material[0], year, artifact))
    db.execute('UPDATE artifacts SET quality=quality+2 WHERE id=?', (artifact,))


def ensure_material_opening(db, sid, material, year, stock):
    """Ensure material opening.

    Parameters: db, sid, material, year, stock.
    """
    if db.execute('SELECT 1 FROM beast_material_openings WHERE settlement=? AND material=?', (sid,material)).fetchone():
        return
    # Older mutation-produced stock may already have movements even though
    # its opening row was never created. Do not double-count those movements.
    balance, earliest = db.execute('''SELECT coalesce(sum(delta),0),min(year) FROM (
        SELECT year,CASE action WHEN 'shed' THEN units WHEN 'infused' THEN -units ELSE 0 END delta
        FROM beast_material_movements WHERE settlement=? AND material=?
        UNION ALL SELECT year,CASE direction WHEN 'created' THEN units ELSE -units END
        FROM habitat_mutation_movements WHERE settlement=? AND material=?)''', (sid,material,sid,material)).fetchone()
    opening = max(0,stock-balance)
    certainty = 'reconstructed' if stock or earliest is not None else 'observed'
    year = min(year,earliest) if earliest is not None else year
    db.execute('''INSERT OR IGNORE INTO beast_material_openings
        (settlement,material,baseline_year,stock,certainty) VALUES(?,?,?,?,?)''',
               (sid, material, year, opening, certainty))
