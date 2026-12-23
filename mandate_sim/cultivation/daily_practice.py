"""Ordinary cultivation competes with work and services in the elapsed year."""

from mandate_sim.cultivation import ambient, conditions
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.rules import get


SCHEMA = """
CREATE TABLE activity_occupancy(
    year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
    occupied INTEGER NOT NULL CHECK(occupied BETWEEN 1 AND 365), PRIMARY KEY(year,person)
);
CREATE TABLE ordinary_practice(
    year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
    site INTEGER NOT NULL REFERENCES settlements(id), technique INTEGER REFERENCES techniques(id),
    days INTEGER NOT NULL CHECK(days BETWEEN 0 AND 365), desired_days INTEGER NOT NULL,
    requested INTEGER NOT NULL, supplied INTEGER NOT NULL,
    base_gain INTEGER NOT NULL DEFAULT 0, method_gain INTEGER NOT NULL DEFAULT 0,
    strain INTEGER NOT NULL DEFAULT 0, outcome TEXT NOT NULL,
    PRIMARY KEY(year,person), CHECK(days<=desired_days AND supplied BETWEEN 0 AND requested)
);
CREATE INDEX practice_by_individual ON ordinary_practice(person,year DESC);
CREATE INDEX practice_by_site ON ordinary_practice(site,year,person);
"""

CALCULATION_SCHEMA = """
CREATE TABLE technique_practice_calculations(
    person INTEGER NOT NULL, year INTEGER NOT NULL,
    compatibility_pct INTEGER NOT NULL CHECK(compatibility_pct BETWEEN 0 AND 100),
    affinity_match INTEGER NOT NULL CHECK(affinity_match IN (0,1)),
    potential INTEGER NOT NULL CHECK(potential>=0), interference_penalty INTEGER NOT NULL CHECK(interference_penalty>=0),
    PRIMARY KEY(person,year), FOREIGN KEY(person,year) REFERENCES technique_practice_years(person,year)
);
"""


def allocate(db, year, preset):
    """Commit spare days before ordinary production is settled."""
    target = get(db, 'practice-days')
    if not target:
        return
    rows = db.execute("""WITH methods AS (
        SELECT k.person,k.technique,row_number() OVER (PARTITION BY k.person ORDER BY
            1+k.mastery/18+t.power/5+(t.affinity=p.root)*2+
            coalesce((v.coherence+v.efficiency)/50,0) DESC,k.mastery DESC,k.technique) choice
        FROM knowledge k JOIN techniques t ON t.id=k.technique JOIN people p ON p.id=k.person
        LEFT JOIN technique_forms v ON v.technique=t.id
        WHERE k.mastery>=15 AND p.death IS NULL AND p.realm<10 AND
            (p.physique>0 OR t.affinity=0 OR t.affinity=p.root)
    )
    SELECT p.id,p.home,p.root,p.realm,p.ambition,s.shortage,m.technique,
        365-coalesce(o.occupied,0)-coalesce((SELECT sum(c.days) FROM economic_labor_claims c
            WHERE c.person=p.id AND c.year=?),0)
    FROM people p JOIN settlements s ON s.id=p.home
    LEFT JOIN methods m ON m.person=p.id AND m.choice=1
    LEFT JOIN activity_occupancy o ON o.person=p.id AND o.year=?
    WHERE p.death IS NULL AND p.realm<10 AND ?-p.birth>=14
      AND NOT EXISTS(SELECT 1 FROM path_seals z WHERE z.person=p.id AND z.ended IS NULL)
      AND (m.technique IS NOT NULL OR (?<>'dawn' AND (p.root>0 OR p.physique>0)))
      AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
      AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
      AND NOT EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
      AND NOT EXISTS(SELECT 1 FROM ordinary_practice a WHERE a.person=p.id AND a.year=?)
    ORDER BY p.home,(p.id*7919+?*65537)%104729,p.id""", (year, year, year, preset, year, year)).fetchall()
    for person, site, root, realm, ambition, shortage, method, free in rows:
        desired = min(180, max(1, target * (70 + ambition // 2) // 100))
        if shortage:
            desired = max(1, desired // 3)
        days = max(0, min(desired, free))
        if days < 7:
            continue
        ask = max(1, ((2 + realm + int(method is not None)) * days + target - 1) // target)
        granted = ambient.draw(db, year, site, person, root,
                               'ordinary practice', str(method or 0), ask)
        days = days * granted // ask
        db.execute("""INSERT INTO ordinary_practice
            (year,person,site,technique,days,desired_days,requested,supplied,outcome)
            VALUES(?,?,?,?,?,?,?,?,?)""", (year, person, site, method, days, desired, ask, granted,
                                           'reserved' if days else 'field exhausted'))


def settle(db, year, preset):
    """Settle.

    Parameters: db, year, preset.
    """
    rows = db.execute("""SELECT a.person,a.site,a.technique,a.days,a.desired_days,
        p.root,p.bone,p.physique,p.aptitude,s.qi,k.mastery,t.power,t.affinity,
        sr.primary_affinity,sr.secondary_affinity,sr.intake,sr.capacity,sr.latent_channel,
        coalesce(v.coherence,0),coalesce(v.efficiency,0),coalesce(v.strain,0),
        p.death IS NOT NULL OR p.home<>a.site OR p.realm>=10 OR
        EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL) OR
        EXISTS(SELECT 1 FROM away_residents x WHERE x.person=p.id)
        FROM ordinary_practice a JOIN people p ON p.id=a.person JOIN settlements s ON s.id=a.site
        LEFT JOIN knowledge k ON k.person=a.person AND k.technique=a.technique
        LEFT JOIN techniques t ON t.id=k.technique LEFT JOIN technique_forms v ON v.technique=t.id
        LEFT JOIN spiritual_roots sr ON sr.person=p.id
        WHERE a.year=? AND a.outcome='reserved' ORDER BY a.person""", (year,)).fetchall()
    for row in rows:
        (person, site, method, days, desired, root, bone, physique, aptitude, qi, mastery, power, affinity,
         root_primary, root_secondary, root_intake, root_capacity, root_latent, coherence, efficiency, stress, blocked) = row
        if blocked or method is not None and (mastery is None or mastery < 15):
            db.execute("""UPDATE ordinary_practice SET outcome='interrupted'
                WHERE year=? AND person=?""", (year, person))
            continue
        base = 0
        if preset == 'dawn':
            base = aptitude // 22 + 3 * bone + 2 * physique
        elif root or physique:
            base = 1 + aptitude // 15 + 3 * bone + 2 * physique + \
                2 * int(root >= 6) + int(aptitude >= 97) + qi // 30
        conditions.practice(db, year, person, method, stress)
        base = max(0, base * days // desired - conditions.penalty(db, person, 'discordant echo'))
        gain = strain = 0
        if method is not None:
            from mandate_sim.cultivation import personal_styles
            style_eff, style_strain = personal_styles.style_bonus(db, person, method)
            eff_total = max(0, min(100, efficiency + style_eff))
            stress_total = max(0, min(100, stress + style_strain))
            # Modern root records refine, but never erase, legacy root compatibility.
            # Technique affinities are legacy numeric channels: 0 is universal and
            # Match the canonical legacy root enumeration, including rare channels.
            from mandate_sim.cultivation.genetics_expression import LEGACY_CHANNELS
            affinity_name = LEGACY_CHANNELS[affinity] if affinity and 0 < affinity < len(LEGACY_CHANNELS) else None
            root_match = int(affinity == root)
            root_factor = 100
            if root and root_intake is not None and affinity_name:
                compatible = (root_primary in (affinity_name, 'balanced') or root_secondary == affinity_name or root_latent == affinity_name)
                root_factor = max(25, min(root_intake, root_capacity) if compatible else min(root_intake, root_capacity) // 4)
                root_match = int(compatible)
            potential = 1 + mastery // 18 + power // 5 + \
                root_match * 2 + (coherence + eff_total) // 50
            interference = conditions.penalty(db, person, 'method interference')
            gain = max(0, potential * root_factor // 100 * days // desired - interference)
            strain = max(0, (stress_total - 35) // 12) * days // desired
            if gain:
                db.execute("""INSERT INTO technique_practice_years
                    (person,year,technique,progress_gain,mastery,power,root,coherence,efficiency,
                     form_strain,foundation_strain,applied) VALUES(?,?,?,?,?,?,?,?,?,?,?,1)""",
                           (person, year, method, gain, mastery, power, root, coherence, eff_total, stress_total, strain))
                db.execute('INSERT INTO technique_practice_calculations VALUES(?,?,?,?,?,?)',
                           (person,year,root_factor,root_match,potential,interference))
        if strain:
            db.execute("""INSERT OR IGNORE INTO cultivation_foundations(person,quality)
                SELECT id,min(93,20+aptitude/4+comprehension/5) FROM people WHERE id=?""", (person,))
            db.execute('UPDATE cultivation_foundations SET strain=min(100,strain+?) WHERE person=?',
                       (strain, person))
        db.execute('UPDATE people SET progress=progress+? WHERE id=?', (base + gain, person))
        db.execute("""UPDATE ordinary_practice SET base_gain=?,method_gain=?,strain=?,outcome='practiced'
            WHERE year=? AND person=?""", (base, gain, strain, year, person))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for row in page_rows(db, """SELECT year,site,technique,days,desired_days,requested,supplied,
        base_gain,method_gain,strain,outcome FROM ordinary_practice WHERE person=?
        ORDER BY year DESC""", (person,), page):
        year, site, method, days, desired, asked, received, base, gain, strain, outcome = row
        print(f'{year} | site #{site} | {outcome} | {days}/{desired} days | ambient qi {received}/{asked}')
        print(
            f'  Method {method or "unassisted"} | base +{base} | technique +{gain} | strain +{strain}')
