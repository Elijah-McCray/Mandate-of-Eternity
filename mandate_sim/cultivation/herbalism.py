"""Wild herb populations, harvest stock, and settlement medicine."""

from dataclasses import dataclass
from random import Random

from mandate_sim.world.civilization import record
from mandate_sim.world.fields import renewal
from mandate_sim.cultivation import symbiosis


SCHEMA = """
CREATE TABLE herb_patches(
    settlement INTEGER NOT NULL REFERENCES settlements(id), herb TEXT NOT NULL,
    wild INTEGER NOT NULL CHECK(wild>=0), capacity INTEGER NOT NULL CHECK(capacity>0),
    stock INTEGER NOT NULL CHECK(stock>=0), PRIMARY KEY(settlement,herb)
);
CREATE TABLE herbal_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL, herb TEXT NOT NULL,
    gathered INTEGER NOT NULL, remaining INTEGER NOT NULL, stored INTEGER NOT NULL,
    PRIMARY KEY(settlement,year,herb)
);
CREATE TABLE medicine_stock(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    doses INTEGER NOT NULL DEFAULT 0 CHECK(doses>=0),
    prepared INTEGER NOT NULL DEFAULT 0 CHECK(prepared>=0)
);
CREATE TABLE treatments(
    episode INTEGER PRIMARY KEY REFERENCES illness_episodes(id), year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id), healer INTEGER REFERENCES people(id)
);
CREATE INDEX treatments_by_settlement ON treatments(settlement,year);
"""

SERVICE_SCHEMA = """
CREATE TABLE medicine_preparation_services(
    id INTEGER PRIMARY KEY, year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    healer INTEGER NOT NULL REFERENCES people(id), herb TEXT NOT NULL,
    units INTEGER NOT NULL CHECK(units>0)
);
CREATE INDEX medicine_preparation_site ON medicine_preparation_services(settlement,year,id);
CREATE INDEX medicine_preparation_healer ON medicine_preparation_services(healer,year,id);
"""

ENVIRONMENT_SCHEMA = """
CREATE TABLE herb_environment_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    herb TEXT NOT NULL, field_condition INTEGER NOT NULL CHECK(field_condition BETWEEN 0 AND 100),
    pollution INTEGER NOT NULL CHECK(pollution BETWEEN 0 AND 100),
    natural_growth INTEGER NOT NULL CHECK(natural_growth>=0),
    contamination_loss INTEGER NOT NULL CHECK(contamination_loss>=0),
    PRIMARY KEY(settlement,year,herb)
);
CREATE INDEX herb_environment_site ON herb_environment_years(settlement,year DESC,herb);
"""


@dataclass(frozen=True)
class Herb:
    """Herb data and behavior."""
    name: str
    terrain: tuple
    recovery: int
    spiritual: bool = False


HERBS = (
    Herb('silverleaf', ('forest', 'river valley', 'grassland'), 19),
    Herb('red reed', ('wetland', 'river valley'), 23),
    Herb('cloud moss', ('highland', 'forest'), 14, True),
)


def register(db, sid, terrain, qi, capacity):
    """Register.

    Parameters: db, sid, terrain, qi, capacity.
    """
    for herb in HERBS:
        potential = capacity // (5 if terrain in herb.terrain else 28)
        if herb.spiritual:
            potential = potential * max(15, qi) // 100
        if potential:
            db.execute('INSERT INTO herb_patches VALUES(?,?,?,?,0)',
                       (sid, herb.name, max(1, potential * 2 // 3), potential))
    db.execute('INSERT INTO medicine_stock(settlement) VALUES(?)', (sid,))


def install(db):
    """Install.

    Parameters: db.
    """
    for row in db.execute('SELECT id,terrain,qi,capacity FROM settlements ORDER BY id').fetchall():
        register(db, *row)


def gather(db, year, salt):
    """Gather.

    Parameters: db, year, salt.
    """
    rng = Random(salt ^ 39243943)
    herbs = {herb.name: herb for herb in HERBS}
    for sid, kind, wild, capacity, stock, workers, shortage, field_condition, pollution in db.execute('''SELECT
            p.settlement,p.herb,p.wild,p.capacity,p.stock,i.healers,s.shortage,
            coalesce(f.condition,100),coalesce(f.pollution,0)
        FROM herb_patches p JOIN harvest_inputs i ON i.settlement=p.settlement
        JOIN settlements s ON s.id=p.settlement
        LEFT JOIN field_sources f ON f.site=p.settlement ORDER BY p.settlement,p.herb''').fetchall():
        descriptor = herbs[kind]
        growth = (capacity - wild) * descriptor.recovery // 100 + rng.randrange(3)
        if descriptor.spiritual:
            growth = renewal(db, sid, growth)
        growth += symbiosis.dispersal(db, year, sid, kind, wild, capacity, growth)
        natural_growth = max(0, growth)
        contamination = min(natural_growth, max(0, pollution - 20) // 18)
        growth = max(0, natural_growth - contamination)
        wild = min(capacity, wild + growth)
        # Harvest less while the patch recovers. Severe shortages pull workers
        # away from routine gathering and leave medicines harder to prepare.
        sustainable = wild * (1 if wild * 5 < capacity * 2 else 3) // 10
        gathered = min(sustainable, workers * (1 if shortage else 3), max(0, capacity - stock))
        remaining = wild - gathered
        stored = max(0, stock - stock // 12) + gathered
        db.execute('UPDATE herb_patches SET wild=?,stock=? WHERE settlement=? AND herb=?',
                   (remaining, stored, sid, kind))
        db.execute('INSERT INTO herbal_years VALUES(?,?,?,?,?,?)',
                   (sid, year, kind, gathered, remaining, stored))
        db.execute('INSERT INTO herb_environment_years VALUES(?,?,?,?,?,?,?)',
                   (sid, year, kind, field_condition, pollution, natural_growth, contamination))


def prepare(db, year):
    """Prepare.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity, clinic_operations

    for sid, healers, policy, doses in db.execute('''SELECT
        h.settlement,
        h.healers,
        c.policy,
        m.doses
    FROM harvest_inputs h JOIN councils c ON c.settlement=h.settlement
            JOIN medicine_stock m ON m.settlement=h.settlement
            WHERE h.healers>0 ORDER BY h.settlement''').fetchall():
        base_limit = max(0, healers * (3 if policy == 'clinics' else 2) - doses)
        clinic_places = clinic_operations.slots(db, sid, year, 'medicine preparation')
        limit = base_limit + clinic_places
        if not limit:
            continue
        staff = db.execute('''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 20 AND 70
              AND f.profession='healer'
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 16''', (sid, year)).fetchall()
        slots = labor_capacity.service_slots(
            db, year, (row[0] for row in staff), 'medical service', 8)
        limit = min(limit, len(slots))
        if not limit:
            continue
        made = 0
        for herb, stock in db.execute('''SELECT
            herb,
            stock
        FROM herb_patches
                WHERE settlement=? AND herb IN ('silverleaf','red reed') AND stock>=2
                ORDER BY stock DESC,herb''', (sid,)).fetchall():
            units = min(stock // 2, limit - made)
            db.execute('UPDATE herb_patches SET stock=stock-? WHERE settlement=? AND herb=?',
                       (2 * units, sid, herb))
            for _ in range(units):
                healer = slots[made]
                service = db.execute('''INSERT INTO medicine_preparation_services
                    (year,settlement,healer,herb,units) VALUES(?,?,?,?,2)''',
                                     (year, sid, healer, herb)).lastrowid
                if made >= base_limit:
                    clinic_operations.admit(db, sid, year, 'medicine preparation',
                                            service, healer, healer)
                labor_capacity.record_service(
                    db, year, healer, 'medical service', 'preparation', service)
                made += 1
            if made == limit:
                break
        db.execute('UPDATE medicine_stock SET doses=doses+?,prepared=prepared+? WHERE settlement=?',
                   (made, made, sid))
        if made >= max(12, healers // 2) and policy == 'clinics':
            record(db, year, 'medicine_prepared', None,
                   f'Settlement #{sid} stockpiled {made} doses')


def treat(db, year):
    """Treat.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity, clinic_operations
    for sid, doses, healers in db.execute('''SELECT
        m.settlement,
        m.doses,
        h.healers
    FROM medicine_stock m
        JOIN harvest_inputs h ON h.settlement=m.settlement WHERE m.doses>0 AND h.healers>0
        AND EXISTS (SELECT 1 FROM illness_episodes e JOIN people p ON p.id=e.person
            WHERE e.resolved IS NULL AND p.home=m.settlement AND p.death IS NULL)
        ORDER BY m.settlement''').fetchall():
        staff = db.execute('''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 20 AND 70 AND f.profession='healer'
            AND NOT EXISTS (SELECT 1 FROM illness_episodes e WHERE e.person=p.id AND e.resolved IS NULL)
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 8''', (sid, year)).fetchall()
        slots = labor_capacity.service_slots(
            db, year, (row[0] for row in staff), 'medical service', 8)
        if not slots:
            continue
        clinic_places = clinic_operations.slots(db, sid, year, 'treatment')
        base_limit = max(1, healers * 2)
        service_limit = base_limit + clinic_places
        patients = db.execute('''SELECT e.id FROM illness_episodes e JOIN people p ON p.id=e.person
            WHERE p.home=? AND p.death IS NULL AND e.resolved IS NULL
              AND NOT EXISTS (SELECT 1 FROM treatments t WHERE t.episode=e.id)
            ORDER BY CASE WHEN ?-p.birth<8 OR ?-p.birth>65 THEN 0 ELSE 1 END,
                     p.realm,e.began,e.id LIMIT ?''',
                              (sid, year, year, min(doses, len(slots), service_limit))).fetchall()
        completed = 0
        for index, (episode,) in enumerate(patients):
            provider = slots[index]
            if index >= base_limit:
                patient = db.execute(
                    'SELECT person FROM illness_episodes WHERE id=?', (episode,)).fetchone()[0]
                if not clinic_operations.admit(db, sid, year, 'treatment', episode, patient, provider):
                    continue
            db.execute('INSERT INTO treatments VALUES(?,?,?,?)', (episode, year, sid, provider))
            labor_capacity.record_service(
                db, year, slots[index], 'medical service', 'treatment', episode)
            completed += 1
        db.execute('UPDATE medicine_stock SET doses=doses-? WHERE settlement=?', (completed, sid))


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    row = db.execute(
        'SELECT doses,prepared FROM medicine_stock WHERE settlement=?', (sid,)).fetchone()
    if row is None:
        print('No such settlement.')
        return
    print(f'Medicine doses available {row[0]:,} | lifetime doses prepared {row[1]:,}')
    for herb, wild, capacity, stock in db.execute('''SELECT
        herb,
        wild,
        capacity,
        stock
    FROM herb_patches
        WHERE settlement=? ORDER BY herb''', (sid,)):
        print(f'{herb} | wild {wild:,}/{capacity:,} | stored {stock:,}')
    for year, herb, gathered, remaining, stored in db.execute('''SELECT
        year,
        herb,
        gathered,
        remaining,
        stored
    FROM herbal_years WHERE settlement=? ORDER BY year DESC,herb LIMIT 20''', (sid,)):
        print(f'  Year {year} | {herb}: gathered {gathered}, wild remaining {remaining}, stored {stored}')
        environment = db.execute('''SELECT
            field_condition,
            pollution,
            natural_growth,
            contamination_loss
        FROM herb_environment_years WHERE settlement=? AND year=? AND herb=?''', (sid, year, herb)).fetchone()
        if environment:
            condition, pollution, growth, loss = environment
            print(f'    Environment | field {condition}/100 | pollution {pollution}/100 | '
                  f'growth {growth} | contamination loss {loss}')
    for year, treated in db.execute('''SELECT year,count(*) FROM treatments WHERE settlement=?
        GROUP BY year ORDER BY year DESC LIMIT 10''', (sid,)):
        print(f'Year {year} | {treated:,} treated')
    for year, prepared, healers in db.execute('''SELECT year,count(*),count(DISTINCT healer)
        FROM medicine_preparation_services WHERE settlement=? GROUP BY year ORDER BY year DESC LIMIT 10''', (sid,)):
        print(f'Year {year} | {prepared:,} medicine doses prepared by {healers:,} recorded healers')
    for year, healer, name, treated, recovered, deaths, ongoing in db.execute('''SELECT t.year,t.healer,p.name,
            count(*) AS treated,coalesce(sum(e.outcome='recovered'),0),coalesce(sum(e.outcome='died'),0),
            coalesce(sum(e.resolved IS NULL),0)
        FROM treatments t JOIN illness_episodes e ON e.id=t.episode
        LEFT JOIN people p ON p.id=t.healer WHERE t.settlement=?
        GROUP BY t.year,t.healer,p.name ORDER BY t.year DESC,treated DESC,t.healer LIMIT 20''', (sid,)):
        label = f'#{healer} {name}' if healer is not None and name else (
            f'#{healer}' if healer is not None else 'unrecorded healer')
        print(f'  {year} | healer {label} | {treated} cases assigned | '
              f'{recovered} recovered, {deaths} deaths, {ongoing} unresolved')
