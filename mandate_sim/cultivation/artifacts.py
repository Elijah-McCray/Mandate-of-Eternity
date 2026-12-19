"""Crafted cultivation implements with durable ownership and provenance."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.fauna import infuse
from mandate_sim.economy.workshops import adjust as craft_material
from mandate_sim.population.expertise import proficiency
from mandate_sim.society.society import rng_for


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
"""

MODELS = ('Jade Focus', 'Spirit Compass', 'Meridian Ring', 'Stillness Bell', 'Resonance Tablet')
GROWTH_STAGES = ('unattuned', 'resonant', 'bonded', 'living treasure')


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
                AND p.realm<4 AND ?-p.birth>=14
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
