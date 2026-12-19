"""Allocate local service lots to actual unmet needs in expiry order."""

from mandate_sim.economy import construct_components
from mandate_sim.economy import labor_capacity

from mandate_sim.economy.production import consume
from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import fields
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE field_readings(
    site INTEGER NOT NULL REFERENCES settlements(id),
    observer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    instrument INTEGER NOT NULL REFERENCES service_lots(id),
    estimated_condition INTEGER NOT NULL,
    estimated_taint INTEGER NOT NULL,
    uncertainty INTEGER NOT NULL,
    PRIMARY KEY(site,year)
);
CREATE TABLE cultivated_strains(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL,
    herb TEXT NOT NULL,
    parent INTEGER REFERENCES cultivated_strains(id),
    started INTEGER NOT NULL,
    bed INTEGER NOT NULL REFERENCES service_lots(id),
    vigor INTEGER NOT NULL CHECK(vigor BETWEEN 0 AND 100),
    tolerance INTEGER NOT NULL CHECK(tolerance BETWEEN 0 AND 100),
    maturity INTEGER NOT NULL,
    harvest INTEGER,
    yield_units INTEGER,
    FOREIGN KEY(site,herb) REFERENCES herb_patches(settlement,herb)
);
CREATE UNIQUE INDEX current_herb_bed ON cultivated_strains(site,herb) WHERE harvest IS NULL;
CREATE TABLE civic_constructs(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES settlements(id),
    lot INTEGER NOT NULL REFERENCES service_lots(id),
    steward INTEGER NOT NULL REFERENCES people(id),
    installed INTEGER NOT NULL,
    reliability INTEGER NOT NULL,
    wear INTEGER NOT NULL DEFAULT 0 CHECK(wear BETWEEN 0 AND 100),
    retired INTEGER
);
CREATE UNIQUE INDEX active_tender ON civic_constructs(site) WHERE retired IS NULL;
CREATE TABLE construct_service(
    machine INTEGER NOT NULL REFERENCES civic_constructs(id),
    year INTEGER NOT NULL,
    facility INTEGER REFERENCES civic_facilities(id),
    expenditure INTEGER NOT NULL,
    restored INTEGER NOT NULL,
    result TEXT NOT NULL,
    PRIMARY KEY(machine,year)
);
CREATE TABLE service_claims(
    site INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    service TEXT NOT NULL,
    subject INTEGER NOT NULL,
    lot INTEGER NOT NULL REFERENCES service_lots(id),
    PRIMARY KEY(site,year,service,subject)
);
"""


def first(db, sql, site, year):
    """First.

    Parameters: db, sql, site, year.
    """
    return db.execute(sql, {'site': site, 'year': year}).fetchone()


def repair(db, site, year, quality):
    """Repair.

    Parameters: db, site, year, quality.
    """
    row = first(db, """
        SELECT f.id,f.integrity FROM formations f JOIN organizations o ON o.id=f.sect
        WHERE f.settlement=:site AND f.retired IS NULL AND f.integrity<80 AND o.dissolved IS NULL
    """, site, year)
    if row:
        identity, health = row
        recovery = min(100 - health, 4 + quality // 8)
        db.execute('UPDATE formations SET integrity=integrity+? WHERE id=?', (recovery, identity))
        return identity, f'formation integrity +{recovery}'


def reinforce(db, site, year, quality):
    """Reinforce.

    Parameters: db, site, year, quality.
    """
    row = first(db, """
        SELECT a.id,a.durability FROM artifacts a JOIN people p ON p.id=a.owner
        WHERE p.home=:site AND p.death IS NULL AND a.lost IS NULL AND a.durability BETWEEN 1 AND 64
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
        ORDER BY a.durability,a.id LIMIT 1
    """, site, year)
    if row:
        identity, durability = row
        gain = min(100 - durability, 4 + quality // 8)
        db.execute('UPDATE artifacts SET durability=durability+? WHERE id=?', (gain, identity))
        return identity, f'artifact durability +{gain}'


def tend(db, site, year, quality):
    """Tend.

    Parameters: db, site, year, quality.
    """
    row = first(db, """
        SELECT q.person,q.channel,q.injury FROM qi_channels q JOIN people p ON p.id=q.person
        WHERE p.home=:site AND p.death IS NULL AND q.injury>0
        AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
        ORDER BY q.injury DESC,q.person,q.channel LIMIT 1
    """, site, year)
    if row:
        person, channel, injury = row
        gain = min(injury, 2 + quality // 10)
        db.execute('UPDATE qi_channels SET injury=injury-? WHERE person=? AND channel=?',
                   (gain, person, channel))
        record(db, year, 'channel_tended', person, f'{channel} injury reduced by {gain}')
        return person, f'{channel} injury -{gain}'


def feed(db, site, year, quality):
    """Feed.

    Parameters: db, site, year, quality.
    """
    row = first(db, """
        SELECT b.id,b.beast,b.trust FROM beast_bonds b JOIN spirit_beasts s ON s.id=b.beast
        JOIN people p ON p.id=b.handler WHERE s.settlement=:site AND p.home=:site
        AND b.ended_year IS NULL AND s.passed IS NULL AND p.death IS NULL AND b.trust<90
        AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
        ORDER BY b.trust,b.id LIMIT 1
    """, site, year)
    if row:
        identity, beast, intimacy = row
        gain = min(100 - intimacy, 1 + quality // 14)
        db.execute('UPDATE beast_bonds SET trust=min(100,trust+?) WHERE id=?',
                   (gain, identity))
        return identity, f'beast #{beast} intimacy +{gain}'


def preserve(db, site, year, quality):
    """Preserve.

    Parameters: db, site, year, quality.
    """
    row = first(db, """
        SELECT f.id,f.condition FROM folios f JOIN libraries l ON l.id=f.library
        WHERE l.settlement=:site AND l.closed IS NULL AND f.expires>:year
            AND f.condition BETWEEN 1 AND 70
        ORDER BY f.condition,f.expires,f.id LIMIT 1
    """, site, year)
    if row:
        identity, health = row
        gain = min(100 - health, quality // 6 + 3)
        db.execute('UPDATE folios SET condition=condition+? WHERE id=?', (gain, identity))
        return identity, f'folio condition +{gain}'


def safeguard(db, site, year, quality):
    """Safeguard.

    Parameters: db, site, year, quality.
    """
    row = first(db, """
        SELECT f.id FROM folios f JOIN libraries l ON l.id=f.library
        WHERE l.settlement=:site AND l.closed IS NULL AND f.expires BETWEEN :year+1 AND :year+4
            AND f.condition>0 AND NOT EXISTS(SELECT 1 FROM service_claims c
                WHERE c.service='folded case' AND c.subject=f.id)
        ORDER BY f.expires,f.id LIMIT 1
    """, site, year)
    if row:
        years = 2 + quality // 10
        db.execute('UPDATE folios SET expires=expires+? WHERE id=?', (years, row[0]))
        return row[0], f'folio protected for {years} additional years'


def soothe(db, site, year, quality):
    """Soothe.

    Parameters: db, site, year, quality.
    """
    from mandate_sim.cultivation.inner_life import change
    row = first(db, """
        SELECT h.id,h.person,h.severity FROM heart_trials h JOIN people p ON p.id=h.person
        WHERE h.ended IS NULL AND p.death IS NULL AND p.home=:site AND h.theme<>'mortality'
        AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
        ORDER BY h.severity DESC,h.id LIMIT 1
    """, site, year)
    if row:
        episode, person, severity = row
        gain = min(severity, 2 + quality // 15)
        change(db, episode, year, -gain, 'community tea gathering')
        return person, f'heart trial #{episode} severity -{gain}'


def music(db, site, year, quality):
    """Music.

    Parameters: db, site, year, quality.
    """
    rows = db.execute("""
        SELECT f.person FROM cultivation_foundations f JOIN people p ON p.id=f.person
        WHERE p.home=? AND p.death IS NULL AND f.strain>0
        AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
        AND NOT EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL)
        ORDER BY f.strain DESC,p.id LIMIT ?
    """, (site, 2 + quality // 20)).fetchall()
    if rows:
        db.executemany(
            'UPDATE cultivation_foundations SET strain=max(0,strain-3) WHERE person=?', rows)
        return site, f'public recital eased strain for {len(rows)} residents'


SIMPLE = {
    'anchor': repair,
    'lining': reinforce,
    'poultice': tend,
    'fodder': feed,
    'seal': preserve,
    'folded case': safeguard,
    'festival tea': soothe,
    'chime': music,
}


def survey(db, site, year, lot, quality, seed):
    """Survey.

    Parameters: db, site, year, lot, quality, seed.
    """
    candidates = db.execute("""SELECT
        p.id,
        p.comprehension,
        f.condition,
        f.pollution
    FROM people p
        JOIN professions r ON r.person=p.id JOIN field_sources f ON f.site=p.home
        WHERE p.home=? AND p.death IS NULL AND r.profession='scribe' AND p.birth<=?-18
        AND NOT EXISTS(SELECT 1 FROM field_readings WHERE site=? AND year=?)
        AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
        ORDER BY r.qualified DESC,p.comprehension DESC,p.id
    """, (site, year, site, year)).fetchall()
    available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                             'scholarly field service', 6)
    if not available:
        return
    person = available[0]
    _, mind, health, taint = next(row for row in candidates if row[0] == person)
    uncertainty = max(2, 32 - (mind + quality) // 7)
    rng = rng_for(seed, 'field instrument', person, lot, year)
    estimates = [min(100, max(0, value + rng.randint(-uncertainty, uncertainty)))
                 for value in (health, taint)]
    db.execute('INSERT INTO field_readings VALUES(?,?,?,?,?,?,?)',
               (site, person, year, lot, *estimates, uncertainty))
    labor_capacity.record_service(db, year, person, 'scholarly field service', 'field reading', lot)
    return person, f'field estimate {estimates[0]}, taint {estimates[1]}, uncertainty {uncertainty}'


def plant(db, site, year, lot, quality, seed):
    """Plant.

    Parameters: db, site, year, lot, quality, seed.
    """
    row = first(db, """
        SELECT herb FROM herb_patches h WHERE settlement=:site AND stock>=1 AND capacity>stock
        AND NOT EXISTS(SELECT 1 FROM cultivated_strains c
            WHERE c.site=:site AND c.herb=h.herb AND c.harvest IS NULL)
        ORDER BY 100*stock/max(1,capacity),herb LIMIT 1
    """, site, year)
    if not row:
        return
    herb = row[0]
    parent = db.execute("""SELECT
        id,
        vigor,
        tolerance
    FROM cultivated_strains
        WHERE site=? AND herb=? AND yield_units>0 ORDER BY yield_units DESC,id DESC LIMIT 1
    """, (site, herb)).fetchone()
    prior, vigor, tolerance = parent or (None, 45, 35)
    rng = rng_for(seed, 'herb strain', site, herb, year)
    vigor = min(100, max(1, (3 * vigor + quality) // 4 + rng.randint(-6, 7)))
    tolerance = min(100, max(1, tolerance + rng.randint(-4, 6)))
    db.execute('UPDATE herb_patches SET stock=stock-1 WHERE settlement=? AND herb=?', (site, herb))
    identity = db.execute("""
        INSERT INTO cultivated_strains(site,herb,parent,started,bed,vigor,tolerance,maturity)
        VALUES(?,?,?,?,?,?,?,?)
    """, (site, herb, prior, year, lot, vigor, tolerance, year + 2 + int(herb == 'cloud moss'))).lastrowid
    return identity, f'planted {herb} with vigor {vigor} and tolerance {tolerance}'


def harvest(db, year):
    """Harvest.

    Parameters: db, year.
    """
    for identity, site, herb, vigor, tolerance, taint, stock, capacity, moisture in db.execute("""
        SELECT c.id,c.site,c.herb,c.vigor,c.tolerance,f.pollution,h.stock,h.capacity,
            coalesce(t.moisture,50)
        FROM cultivated_strains c JOIN field_sources f ON f.site=c.site
        JOIN herb_patches h ON h.settlement=c.site AND h.herb=c.herb
        LEFT JOIN town_climate t ON t.settlement=c.site
        WHERE c.harvest IS NULL AND c.maturity<=? ORDER BY c.id
    """, (year,)).fetchall():
        potential = max(0, vigor + moisture // 2 - max(0, taint - tolerance) * 2)
        amount = min(max(0, capacity - stock), fields.renewal(db, site, potential // 12))
        db.execute('UPDATE herb_patches SET stock=stock+? WHERE settlement=? AND herb=?',
                   (amount, site, herb))
        db.execute('UPDATE cultivated_strains SET harvest=?,yield_units=? WHERE id=?',
                   (year, amount, identity))
        fields.flux(db, site, year, 'cultivation bed', identity, pressure=amount // 2)


def install_construct(db, site, year, lot, quality):
    """Install construct.

    Parameters: db, site, year, lot, quality.
    """
    candidates = db.execute("""
        SELECT p.id FROM people p JOIN professions r ON r.person=p.id
        WHERE p.home=? AND p.death IS NULL AND r.profession='artisan' AND p.birth<=?-18
            AND NOT EXISTS(SELECT 1 FROM civic_constructs WHERE site=? AND retired IS NULL)
            AND EXISTS(SELECT 1 FROM civic_facilities WHERE settlement=? AND closed IS NULL)
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
        ORDER BY r.qualified DESC,p.comprehension DESC,p.id
    """, (site, year, site, site)).fetchall()
    available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                             'construct installation', 4)
    if available:
        steward = available[0]
        machine = db.execute("""
            INSERT INTO civic_constructs(site,lot,steward,installed,reliability) VALUES(?,?,?,?,?)
        """, (site, lot, steward, year, quality)).lastrowid
        labor_capacity.record_service(db, year, steward, 'construct installation',
                                      'civic construct', machine)
        return machine, f'facility tender assigned to #{steward}'


def operate(world, year):
    """Operate.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    rows = db.execute("""
        SELECT c.id,c.site,c.steward,c.reliability,c.wear,p.home,p.death,
            EXISTS(SELECT 1 FROM away_residents WHERE person=c.steward)
        FROM civic_constructs c JOIN people p ON p.id=c.steward
        WHERE c.retired IS NULL AND c.installed<? ORDER BY c.id
    """, (year,)).fetchall()
    for machine, site, steward, reliability, wear, home, death, away in rows:
        if home != site or death is not None or wear >= 100:
            db.execute('UPDATE civic_constructs SET retired=? WHERE id=?', (year, machine))
            record(db, year, 'construct_retired', steward, f'Facility tender #{machine} retired')
            continue
        facility = db.execute("""SELECT
            id,
            condition
        FROM civic_facilities WHERE settlement=? AND closed IS NULL
            AND condition<80 ORDER BY condition,id LIMIT 1
        """, (site,)).fetchone()
        if not facility or away:
            continue
        integrity = construct_components.prepare(db, machine, year)
        if integrity < 15:
            db.execute('INSERT INTO construct_service VALUES(?,?,?,?,?,?)',
                       (machine, year, facility[0], 0, 0, 'component offline'))
            continue
        if not db.execute("""
            UPDATE craft_stock SET units=units-1 WHERE settlement=? AND product='fittings' AND units>0
        """, (site,)).rowcount:
            db.execute('INSERT INTO construct_service VALUES(?,?,?,?,?,?)',
                       (machine, year, facility[0], 0, 0, 'missing fittings'))
            continue
        rng = rng_for(seed, 'construct service', machine, year)
        success = rng.randrange(100) < max(
            5, min(98, 45 + reliability // 2 - wear // 4 - (100 - integrity) // 3))
        gain = min(100 - facility[1], 3 + reliability // 10) if success else 0
        from mandate_sim.economy import facility_history
        facility_history.change(db, facility[0], year, facility[1] + gain, 'construct maintenance')
        db.execute('UPDATE civic_constructs SET wear=min(100,wear+?) WHERE id=?',
                   (7 if success else 14, machine))
        db.execute('INSERT INTO construct_service VALUES(?,?,?,?,?,?)',
                   (machine, year, facility[0], 1, gain, 'repaired' if success else 'stalled'))
        construct_components.wear(db, machine, year, success)
        fields.flux(db, site, year, 'construct', machine, pressure=2)


def apply_lot(db, year, seed, lot, site, name, quality, taint):
    """Settle the service effect and its inventory claim in one savepoint."""
    db.execute('SAVEPOINT apply_public_service_lot')
    try:
        if name in SIMPLE:
            result = SIMPLE[name](db, site, year, quality)
        elif name == 'filter' and taint >= 5:
            gain = min(taint, 3 + quality // 8)
            fields.flux(db, site, year, 'filtration', lot, restoration=gain)
            result = site, f'field remediation {gain}'
        elif name == 'seed bed':
            result = plant(db, site, year, lot, quality, seed)
        elif name == 'gauge':
            result = survey(db, site, year, lot, quality, seed)
        elif name == 'tender':
            result = install_construct(db, site, year, lot, quality)
        else:
            return False
        if not result:
            db.execute('ROLLBACK TO apply_public_service_lot')
            return False
        subject, detail = result
        if not consume(db, lot, year, name, subject, detail):
            db.execute('ROLLBACK TO apply_public_service_lot')
            return False
        db.execute('INSERT INTO service_claims VALUES(?,?,?,?,?)', (site, year, name, subject, lot))
        return True
    except BaseException:
        db.execute('ROLLBACK TO apply_public_service_lot')
        raise
    finally:
        db.execute('RELEASE apply_public_service_lot')


def allocate(world, year):
    """Allocate.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    harvest(db, year)
    operate(world, year)
    used = set(db.execute('SELECT site,service FROM service_claims WHERE year=?', (year,)))
    rows = db.execute("""SELECT
        l.id,
        l.site,
        l.product,
        l.quality,
        f.pollution
    FROM service_lots l
        JOIN field_sources f ON f.site=l.site
        WHERE l.available>l.reserved AND l.expires>? AND l.created<=? ORDER BY l.expires,l.id
    """, (year, year)).fetchall()
    for lot, site, name, quality, taint in rows:
        if (site, name) not in used and apply_lot(db, year, seed, lot, site, name, quality, taint):
            used.add((site, name))


def inspect(db, site, page):
    """Inspect.

    Parameters: db, site, page.
    """
    for year, service, subject, lot, detail in page_rows(db, """
        SELECT c.year,c.service,c.subject,c.lot,u.detail FROM service_claims c
        JOIN service_uses u ON u.lot=c.lot AND u.year=c.year
            AND u.purpose=c.service AND u.subject=c.subject
        WHERE c.site=? ORDER BY c.year DESC,c.service,c.subject
    """, (site,), page):
        print(f'{year} {service} lot #{lot} for #{subject} | {detail}')


def strains(db, site, page):
    """Strains.

    Parameters: db, site, page.
    """
    for identity, herb, parent, year, vigor, tolerance, matures, harvest_year, units in page_rows(db, """
        SELECT id,herb,parent,started,vigor,tolerance,maturity,harvest,yield_units
        FROM cultivated_strains WHERE site=? ORDER BY started DESC,id DESC
    """, (site,), page):
        status = f'harvest {harvest_year}, yield {units}' if harvest_year else f'matures {matures}'
        print(f'#{identity} {herb} planted {year} | vigor {vigor}, tolerance {tolerance} | {status}' +
              (f' | parent #{parent}' if parent else ''))


def machine(db, identity, page):
    """Machine.

    Parameters: db, identity, page.
    """
    row = db.execute("""SELECT
        site,
        steward,
        installed,
        reliability,
        wear,
        retired
    FROM civic_constructs WHERE id=?
    """, (identity,)).fetchone()
    if not row:
        print('Unknown construct.')
        return
    site, steward, installed, reliability, wear, retired = row
    print(f'Site #{site} | steward #{steward} | since {installed} | reliability {reliability} | wear {wear}' +
          (f' | retired {retired}' if retired else ''))
    for year, facility, spent, restored, result in page_rows(db, """
        SELECT year,facility,expenditure,restored,result FROM construct_service
        WHERE machine=? ORDER BY year DESC
    """, (identity,), page):
        print(f'  {year} facility #{facility} | {spent} fittings | restored {restored} | {result}')
