"""Physical body-tempering regimens, medicinal baths, and endurance milestones.

Implements Sections 041, 046, and 079 of the Mandate of Eternity specification:
- Practitioners enrolled in structured body-tempering stages (skin through marrow)
- Medicinal bath support tied to local herb gardens when present
- Strain accumulation, recovery pauses, and progress bonuses on completed cycles
- Paginated observer inspection for active and completed tempering regimens
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE body_tempering_regimens(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL UNIQUE REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    started_year INTEGER NOT NULL,
    method TEXT NOT NULL CHECK(method IN ('iron_skin','stone_sinew','bronze_bone','jade_marrow','furnace_organs')),
    stage INTEGER NOT NULL DEFAULT 1 CHECK(stage BETWEEN 1 AND 5),
    conditioning INTEGER NOT NULL DEFAULT 25 CHECK(conditioning BETWEEN 0 AND 100),
    strain INTEGER NOT NULL DEFAULT 0 CHECK(strain BETWEEN 0 AND 100),
    cycles_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','resting','completed','abandoned'))
);
CREATE INDEX body_temp_by_site ON body_tempering_regimens(settlement,status,id DESC);
"""

METHODS = ('iron_skin', 'stone_sinew', 'bronze_bone', 'jade_marrow', 'furnace_organs')


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _herb_bath_bonus(db, settlement):
    """Herb bath bonus.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'herb_gardens'):
        return 0
    row = db.execute(
        '''SELECT coalesce(sum(plots),0) FROM herb_gardens
           WHERE settlement=? AND status IN ('thriving','active')''',
        (settlement,),
    ).fetchone()
    plots = row[0] if row else 0
    return 4 if plots >= 6 else (2 if plots >= 2 else 0)


def step_regimens(db, year, seed):
    """Enroll practitioners in body-tempering regimens and advance annual cycles."""
    candidates = db.execute(
        '''SELECT
            id,
            home,
            realm
        FROM people
           WHERE death IS NULL AND realm>=1 AND realm<5
             AND NOT EXISTS (SELECT 1 FROM body_tempering_regimens b WHERE b.person=people.id)
           ORDER BY realm DESC,id LIMIT 12'''
    ).fetchall()
    for pid, site, _realm in candidates:
        rng = rng_for(seed, 'body-temp-new', pid, year)
        if rng.randrange(100) >= 22:
            continue
        method = METHODS[rng.randrange(len(METHODS))]
        db.execute(
            '''INSERT OR IGNORE INTO body_tempering_regimens
               (person,settlement,started_year,method,stage,conditioning,strain,status)
               VALUES(?,?,?,?,1,25,0,'active')''',
            (pid, site, year, method),
        )

    rows = db.execute(
        '''SELECT
            b.id,
            b.person,
            b.settlement,
            b.stage,
            b.conditioning,
            b.strain,
            b.cycles_total,
            b.status,
            p.death
        FROM body_tempering_regimens b JOIN people p ON p.id=b.person
           WHERE b.status IN ('active','resting') ORDER BY b.id'''
    ).fetchall()
    for rid, pid, site, stage, cond, strain, cycles, status, death in rows:
        if death is not None:
            db.execute(
                "UPDATE body_tempering_regimens SET status='abandoned' WHERE id=?",
                (rid,),
            )
            continue
        rng = rng_for(seed, 'body-temp-step', rid, year)
        bath = _herb_bath_bonus(db, site)
        if status == 'resting':
            new_strain = max(0, strain - (18 + bath * 2))
            new_status = 'active' if new_strain <= 25 else 'resting'
            db.execute(
                'UPDATE body_tempering_regimens SET strain=?,status=? WHERE id=?',
                (new_strain, new_status, rid),
            )
            continue

        gain = 8 + rng.randrange(10) + bath
        new_cond = min(100, cond + gain)
        new_strain = min(100, strain + max(4, 14 - bath))
        cycles += 1
        new_stage = stage
        if new_cond >= 100 and stage < 5:
            new_stage += 1
            new_cond = 20
            db.execute(
                'UPDATE people SET progress=progress+2 WHERE id=? AND death IS NULL AND realm<10',
                (pid,),
            )
        if new_stage == 5 and new_cond >= 100:
            new_status = 'completed'
        elif new_strain >= 72:
            new_status = 'resting'
        else:
            new_status = 'active'
        db.execute(
            '''UPDATE body_tempering_regimens
               SET stage=?,conditioning=?,strain=?,cycles_total=?,status=?
               WHERE id=?''',
            (new_stage, new_cond, new_strain, cycles, new_status, rid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'body-tempering-enabled'):
        return
    step_regimens(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for rid, pid, site, method, stage, cond, strain, cycles, status, yr in page_rows(
        db,
        '''SELECT id,person,settlement,method,stage,conditioning,strain,cycles_total,status,started_year
           FROM body_tempering_regimens ORDER BY stage DESC,conditioning DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Regimen #{rid} person #{pid} site #{site} {method} [{status}] '
            f'| S{stage} cond {cond}% strain {strain}% | {cycles} cycles | yr {yr}'
        )
