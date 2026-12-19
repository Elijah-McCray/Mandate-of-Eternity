"""Settlement qi reserves, restrained extraction, and sect-funded recovery."""

from mandate_sim.world.civilization import record
from mandate_sim.world.fields import renewal
from mandate_sim.institutions.sect_finance import post


SCHEMA = """
CREATE TABLE spirit_wells(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id), opened INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0), available INTEGER NOT NULL,
    stress INTEGER NOT NULL CHECK(stress BETWEEN 0 AND 100),
    last_year INTEGER NOT NULL, CHECK(available BETWEEN 0 AND capacity)
);
CREATE TABLE spirit_well_years(
    settlement INTEGER NOT NULL REFERENCES spirit_wells(settlement), year INTEGER NOT NULL,
    reserve_start INTEGER NOT NULL, recovered INTEGER NOT NULL, granted INTEGER NOT NULL,
    reserve_end INTEGER NOT NULL, stress INTEGER NOT NULL,
    PRIMARY KEY(settlement,year),
    CHECK(reserve_start+recovered=granted+reserve_end)
);
CREATE TABLE spirit_well_draws(
    settlement INTEGER NOT NULL REFERENCES spirit_wells(settlement), person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, units INTEGER NOT NULL CHECK(units>0), benefit INTEGER NOT NULL CHECK(benefit>0),
    PRIMARY KEY(settlement,person,year)
);
CREATE TABLE spirit_well_restorations(
    settlement INTEGER NOT NULL REFERENCES spirit_wells(settlement), sect INTEGER NOT NULL REFERENCES organizations(id),
    year INTEGER NOT NULL, cost INTEGER NOT NULL CHECK(cost>0), reduction INTEGER NOT NULL CHECK(reduction>0),
    PRIMARY KEY(settlement,year)
);
"""


def register(db, year):
    """Register.

    Parameters: db, year.
    """
    for home, qi in db.execute('''SELECT
        s.id,
        s.qi
    FROM settlements s WHERE s.qi>=59 AND s.population>=100
        AND NOT EXISTS (SELECT 1 FROM spirit_wells x WHERE x.settlement=s.id)
        ORDER BY s.id''').fetchall():
        capacity = 10 + qi // 2
        db.execute('INSERT INTO spirit_wells VALUES(?,?,?,?,0,?)',
                   (home, year, capacity, capacity // 2, year))
        record(db, year, 'spirit_well_opened', None, f'Opened a qi well in settlement #{home}')


def restore(db, home, year, stress):
    """Restore.

    Parameters: db, home, year, stress.
    """
    if stress < 34:
        return 0
    keeper = db.execute('''SELECT o.id FROM organizations o JOIN sect_endowments e ON e.sect=o.id
        JOIN sect_charters c ON c.organization=o.id WHERE o.home=? AND o.kind='sect'
          AND o.dissolved IS NULL AND e.balance>=8 AND c.doctrine IN ('seclusion','outreach')
        ORDER BY e.balance DESC,o.id LIMIT 1''', (home,)).fetchone()
    if not keeper:
        return 0
    if not post(db, keeper[0], year, 'well restoration', -4):
        return 0
    reduction = min(stress, 14)
    db.execute('INSERT INTO spirit_well_restorations VALUES(?,?,?,?,?)',
               (home, keeper[0], year, 4, reduction))
    return reduction


def recipients(db, home, year, preset, limit):
    """Recipients.

    Parameters: db, home, year, preset, limit.
    """
    return db.execute('''SELECT p.id,p.realm,p.bone,coalesce(f.strain,0) FROM cultivation_regimens r
        JOIN people p ON p.id=r.person LEFT JOIN cultivation_foundations f ON f.person=p.id
        WHERE r.home=? AND r.ended IS NULL AND r.opened<? AND p.home=r.home AND p.death IS NULL AND p.realm BETWEEN 1 AND 3
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND (?<>'dawn' OR EXISTS (SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.mastery>=15))
        ORDER BY (r.approach='quiet restoration') DESC,coalesce(f.strain,0) DESC,r.opened,p.id LIMIT ?''',
                      (home, year, preset, limit)).fetchall()


def pulse(world, year):
    """Pulse.

    Parameters: world, year.
    """
    db = world.db
    preset = world.meta('preset')
    for home, capacity, start, stress, qi, shortage, irrigation in db.execute('''SELECT w.settlement,w.capacity,w.available,w.stress,
        s.qi,s.shortage,coalesce(h.irrigation,0) FROM spirit_wells w JOIN settlements s ON s.id=w.settlement
        LEFT JOIN water_years h ON h.settlement=w.settlement AND h.year=?
        WHERE w.opened<? ORDER BY w.settlement''', (year, year)).fetchall():
        stress = max(0, stress - restore(db, home, year, stress))
        gain = min(capacity - start, max(0, 3 + qi // 18 + irrigation //
                   4 - stress // 11 - (4 if shortage else 0)))
        gain = renewal(db, home, gain)
        reserve = start + gain
        allotted = 0
        minimum = capacity // 4
        if shortage == 0 and stress < 75:
            for pid, realm, bone, strain in recipients(db, home, year, preset, 6):
                cost = 2 + realm
                if reserve - cost < minimum:
                    break
                benefit = 3 + realm + bone
                reserve -= cost
                allotted += cost
                db.execute('INSERT INTO spirit_well_draws VALUES(?,?,?,?,?)',
                           (home, pid, year, cost, benefit))
                db.execute('UPDATE people SET progress=progress+? WHERE id=?', (benefit, pid))
                if strain >= 10:
                    db.execute(
                        'UPDATE cultivation_foundations SET strain=max(0,strain-3) WHERE person=?', (pid,))
        stress = max(0, min(100, stress + max(0, allotted - gain) - max(0, (gain - allotted) // 2)))
        db.execute('UPDATE spirit_wells SET available=?,stress=?,last_year=? WHERE settlement=?',
                   (reserve, stress, year, home))
        db.execute('INSERT INTO spirit_well_years VALUES(?,?,?,?,?,?,?)',
                   (home, year, start, gain, allotted, reserve, stress))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    register(world.db, year)
    pulse(world, year)


def inspect(db, home):
    """Inspect.

    Parameters: db, home.
    """
    well = db.execute(
        'SELECT opened,available,capacity,stress FROM spirit_wells WHERE settlement=?', (home,)).fetchone()
    if well is None:
        print('No spirit well is recorded in that settlement.')
        return
    print(f'Settlement #{home} | opened {well[0]} | reserve {well[1]}/{well[2]} | stress {well[3]}')
    for year, gain, poured, left, stress in db.execute('''SELECT
        year,
        recovered,
        granted,
        reserve_end,
        stress
    FROM spirit_well_years WHERE settlement=? ORDER BY year DESC LIMIT 15''', (home,)):
        print(f'  Year {year} | renewed {gain} | drawn {poured} | remaining {left} | stress {stress}')
