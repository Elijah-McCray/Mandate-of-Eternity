"""Binding spiritual oaths with fulfillment, expiry, and strain backlash on breach.

Implements Sections 019, 028, and 091 of the Mandate of Eternity specification:
- Records formal `spiritual_oaths` (`secrecy`, `service`, `non_harm`, `tutelage`)
  sworn by living cultivators.
- Applies real physiological backlash directly to `meridian_strain_records`
  when an active oath is breached rather than treating vows as pure flavor.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE spiritual_oaths(
    id INTEGER PRIMARY KEY,
    swearer INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    oath_kind TEXT NOT NULL CHECK(oath_kind IN ('secrecy','service','non_harm','tutelage')),
    sworn_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    backlash_strain INTEGER NOT NULL CHECK(backlash_strain BETWEEN 5 AND 30),
    status TEXT NOT NULL CHECK(status IN ('active','fulfilled','breached','released_death')),
    CHECK(expires_year>sworn_year)
);
CREATE INDEX so_by_swearer_status ON spiritual_oaths(swearer,status);
"""

KINDS = ('secrecy', 'service', 'non_harm', 'tutelage')


@dataclass(frozen=True)
class OathResolution:
    """Compact summary of resolving a binding spiritual oath."""
    status: str
    backlash: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_oaths(db, year, seed):
    has_strain = _has_table(db, 'meridian_strain_records')
    rows = db.execute(
        '''SELECT o.id,o.swearer,o.expires_year,o.backlash_strain,p.death
           FROM spiritual_oaths o
           JOIN people p ON p.id=o.swearer
           WHERE o.status='active'
           ORDER BY o.id LIMIT 32'''
    ).fetchall()
    for oid, swearer, exp_y, backlash, death in rows:
        if death is not None:
            db.execute("UPDATE spiritual_oaths SET status='released_death' WHERE id=?", (oid,))
            continue
        if year >= exp_y:
            db.execute("UPDATE spiritual_oaths SET status='fulfilled' WHERE id=?", (oid,))
            continue
        rng = rng_for(seed, 'oath-check', oid, year)
        if rng.randrange(100) < 7:
            db.execute("UPDATE spiritual_oaths SET status='breached' WHERE id=?", (oid,))
            if has_strain:
                db.execute(
                    '''UPDATE meridian_strain_records
                       SET strain_load=min(100,strain_load+?),updated_year=?
                       WHERE person=?''',
                    (backlash, year, swearer),
                )
    candidates = db.execute(
        '''SELECT p.id,p.home FROM people p
           WHERE p.death IS NULL AND p.realm>=2
             AND NOT EXISTS (
                 SELECT 1 FROM spiritual_oaths o WHERE o.swearer=p.id AND o.status='active'
             )
           ORDER BY p.realm DESC,p.id LIMIT 12'''
    ).fetchall()
    for pid, site_id in candidates:
        rng = rng_for(seed, 'oath-swear', pid, year)
        if rng.randrange(100) >= 18:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        span = 5 + rng.randrange(8)
        backlash = 8 + rng.randrange(13)
        db.execute(
            '''INSERT INTO spiritual_oaths
               (swearer,settlement,oath_kind,sworn_year,expires_year,backlash_strain,status)
               VALUES(?,?,?,?,?,?,'active')''',
            (pid, site_id, kind, year, year + span, backlash),
        )


def step(world, year):
    if not rules.get(world.db, 'karma-oaths-enabled'):
        return
    _step_oaths(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active, fulfilled, and breached binding spiritual oaths."""
    for oid, sw, site_id, kind, sy, ey, back, status in page_rows(
        db,
        '''SELECT id,swearer,settlement,oath_kind,sworn_year,expires_year,backlash_strain,status
           FROM spiritual_oaths ORDER BY status='breached' DESC,status='active' DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Oath #{oid} | person #{sw} (site #{site_id}) | {kind} | '
            f'yr {sy}-{ey} | backlash {back} | {status}'
        )
