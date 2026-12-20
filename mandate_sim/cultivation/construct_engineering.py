"""Spiritual construct and puppet engineering, power cells, and maintenance.

Implements Section 104 of the Mandate of Eternity specification:
- Models constructed puppets/automata with chassis material, control mode,
  power-reserve drain, structural integrity, and assigned civic/guard roles.
- Consumes `ore` or `timber` from `material_lots` when built when available.
- Tracks wear, funded repairs, dormancy on depleted charge, and retirement.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE engineered_constructs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    creator INTEGER REFERENCES people(id),
    built_year INTEGER NOT NULL,
    chassis TEXT NOT NULL CHECK(chassis IN ('wood_frame','iron_shell','bronze_guard','jade_golem')),
    role TEXT NOT NULL CHECK(role IN ('hauling','guarding','archive_watch','sluice_tending')),
    charge INTEGER NOT NULL DEFAULT 85 CHECK(charge BETWEEN 0 AND 100),
    integrity INTEGER NOT NULL DEFAULT 92 CHECK(integrity BETWEEN 0 AND 100),
    cycles_completed INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','dormant','damaged','retired'))
);
CREATE TABLE construct_maintenance_logs(
    id INTEGER PRIMARY KEY,
    construct INTEGER NOT NULL REFERENCES engineered_constructs(id),
    year INTEGER NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('built','recharged','repaired','faulted','retired')),
    note TEXT NOT NULL
);
CREATE INDEX eng_construct_by_site ON engineered_constructs(settlement,status,id DESC);
CREATE INDEX construct_log_by_unit ON construct_maintenance_logs(construct,year DESC,id DESC);
"""

CHASSES = ('wood_frame', 'iron_shell', 'bronze_guard', 'jade_golem')
ROLES = ('hauling', 'guarding', 'archive_watch', 'sluice_tending')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_constructs(db, year, seed):
    """Build new constructs from available materials and run annual upkeep/charge cycles."""
    sites = db.execute(
        '''SELECT s.id,e.treasury FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=80 AND e.treasury>=28
             AND (SELECT count(*) FROM engineered_constructs c
                  WHERE c.settlement=s.id AND c.status<>'retired')<2
           ORDER BY s.qi DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'construct-new', site, year)
        if rng.randrange(100) >= 16:
            continue
        mat_used = None
        if _has_table(db, 'material_lots'):
            lot = db.execute(
                '''SELECT id,material FROM available_material_lots
                   WHERE current_site=? AND material IN ('ore','timber') AND remaining_qty>=2
                   ORDER BY grade DESC,id LIMIT 1''',
                (site,),
            ).fetchone()
            if lot:
                updated = db.execute(
                    '''UPDATE material_lots
                       SET consumed_qty=consumed_qty+2,remaining_qty=remaining_qty-2,
                           status=CASE WHEN remaining_qty-2=0 THEN 'exhausted' ELSE 'partial' END
                       WHERE id=? AND remaining_qty>=2''',
                    (lot[0],),
                ).rowcount
                if updated:
                    mat_used = f'lot #{lot[0]} ({lot[1]})'
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-14 WHERE settlement=? AND treasury>=28',
            (site,),
        ).rowcount:
            creator = db.execute(
                'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY realm DESC,id LIMIT 1',
                (site,),
            ).fetchone()
            chassis = CHASSES[rng.randrange(len(CHASSES))]
            role = ROLES[rng.randrange(len(ROLES))]
            cur = db.execute(
                '''INSERT INTO engineered_constructs
                   (settlement,creator,built_year,chassis,role,charge,integrity,status)
                   VALUES(?,?,?,?,?,85,92,'active')''',
                (site, creator[0] if creator else None, year, chassis, role),
            )
            note = f'Constructed using {mat_used}.' if mat_used else 'Constructed from treasury stock.'
            db.execute(
                '''INSERT INTO construct_maintenance_logs(construct,year,action,note)
                   VALUES(?,?,'built',?)''',
                (cur.lastrowid, year, note),
            )

    rows = db.execute(
        '''SELECT id,settlement,charge,integrity,cycles_completed,status
           FROM engineered_constructs WHERE status<>'retired' ORDER BY id'''
    ).fetchall()
    for cid, site, charge, integ, cycles, status in rows:
        rng = rng_for(seed, 'construct-step', cid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        new_charge = max(0, min(100, charge - (8 + rng.randrange(6)) + (16 if paid else 0)))
        new_integ = max(0, min(100, integ - (3 + rng.randrange(3))))
        if new_integ < 45 and paid:
            new_integ = min(100, new_integ + 24)
            db.execute(
                '''INSERT INTO construct_maintenance_logs(construct,year,action,note)
                   VALUES(?,?,'repaired',?)''',
                (cid, year, f'Repaired integrity to {new_integ}%.'),
            )
        if new_integ == 0:
            new_status = 'retired'
            db.execute(
                '''INSERT INTO construct_maintenance_logs(construct,year,action,note)
                   VALUES(?,?,'retired','Chassis structural failure.')''',
                (cid, year),
            )
        elif new_integ < 32:
            new_status = 'damaged'
            db.execute(
                '''INSERT INTO construct_maintenance_logs(construct,year,action,note)
                   VALUES(?,?,'faulted',?)''',
                (cid, year, f'Low integrity ({new_integ}%).'),
            )
        elif new_charge < 15:
            new_status = 'dormant'
        else:
            new_status = 'active'
            cycles += 1
        db.execute(
            '''UPDATE engineered_constructs
               SET charge=?,integrity=?,cycles_completed=?,status=?
               WHERE id=?''',
            (new_charge, new_integ, cycles, new_status, cid),
        )


def step(world, year):
    if not rules.get(world.db, 'construct-engineering-enabled'):
        return
    step_constructs(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for cid, site, yr, chassis, role, charge, integ, cycles, status in page_rows(
        db,
        '''SELECT id,settlement,built_year,chassis,role,charge,integrity,cycles_completed,status
           FROM engineered_constructs ORDER BY cycles_completed DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Construct #{cid} site #{site} {chassis}/{role} [{status}] '
            f'| chg {charge}% int {integ}% | {cycles} cycles | yr {yr}'
        )
