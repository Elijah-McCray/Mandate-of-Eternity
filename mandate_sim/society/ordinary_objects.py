"""Everyday household and ritual objects, wear, repairs, and heirloom transfer.

Implements Section 108 of the Mandate of Eternity specification:
- Tracks non-combat ordinary objects (`tea_set`, `bronze_bell`, `inkstone`,
  `family_lantern`, `altar_vessel`) with condition, age, and provenance.
- Transfers heirloom ownership cleanly to living kin on owner death rather than
  deleting or duplicating items.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE everyday_ritual_objects(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    owner_person INTEGER REFERENCES people(id),
    object_kind TEXT NOT NULL CHECK(object_kind IN ('tea_set','bronze_bell','inkstone','family_lantern','altar_vessel')),
    made_year INTEGER NOT NULL,
    condition INTEGER NOT NULL DEFAULT 90 CHECK(condition BETWEEN 0 AND 100),
    transfers_total INTEGER NOT NULL DEFAULT 0,
    ritual_uses INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('kept','worn','heirloom','broken'))
);
CREATE INDEX everyday_obj_by_site ON everyday_ritual_objects(settlement,status,id DESC);
CREATE TABLE everyday_object_events(
    id INTEGER PRIMARY KEY,
    object_id INTEGER NOT NULL REFERENCES everyday_ritual_objects(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('made','used','repaired','inherited','broken')),
    prior_owner INTEGER REFERENCES people(id),
    new_owner INTEGER REFERENCES people(id),
    condition_before INTEGER NOT NULL CHECK(condition_before BETWEEN 0 AND 100),
    condition_after INTEGER NOT NULL CHECK(condition_after BETWEEN 0 AND 100),
    detail TEXT NOT NULL
);
CREATE INDEX everyday_object_event_history ON everyday_object_events(object_id,year DESC,id DESC);
"""

KINDS = ('tea_set', 'bronze_bell', 'inkstone', 'family_lantern', 'altar_vessel')

OBJECT_EVENTS_MIGRATION_SCHEMA = """
CREATE TABLE IF NOT EXISTS everyday_object_events(
    id INTEGER PRIMARY KEY, object_id INTEGER NOT NULL REFERENCES everyday_ritual_objects(id), year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('made','used','repaired','inherited','broken')),
    prior_owner INTEGER REFERENCES people(id), new_owner INTEGER REFERENCES people(id),
    condition_before INTEGER NOT NULL CHECK(condition_before BETWEEN 0 AND 100),
    condition_after INTEGER NOT NULL CHECK(condition_after BETWEEN 0 AND 100), detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS everyday_object_event_history ON everyday_object_events(object_id,year DESC,id DESC);
"""


def _event(db, object_id, year, kind, before, after, detail, prior_owner=None, new_owner=None):
    db.execute('''INSERT INTO everyday_object_events
                  (object_id,year,kind,prior_owner,new_owner,condition_before,condition_after,detail)
                  VALUES(?,?,?,?,?,?,?,?)''',
               (object_id, year, kind, prior_owner, new_owner, before, after, detail))


def step_objects(db, year, seed):
    """Craft ordinary objects and track wear, repair, ritual use, and inheritance."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 14').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'hh-obj-new', site, year)
        if rng.randrange(100) >= 18:
            continue
        owner = db.execute(
            'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY birth ASC,id LIMIT 1',
            (site,),
        ).fetchone()
        kind = KINDS[rng.randrange(len(KINDS))]
        cur = db.execute(
            '''INSERT INTO everyday_ritual_objects
               (settlement,owner_person,object_kind,made_year,condition,status)
               VALUES(?,?,?,?,90,'kept')''',
            (site, owner[0] if owner else None, kind, year),
        )
        _event(db, cur.lastrowid, year, 'made', 90, 90, f'Local {kind} made at site #{site}.',
               new_owner=owner[0] if owner else None)

    rows = db.execute(
        '''SELECT id,settlement,owner_person,made_year,condition,transfers_total,ritual_uses
           FROM everyday_ritual_objects WHERE status<>'broken' ORDER BY id LIMIT 60'''
    ).fetchall()
    for oid, site, owner, made_yr, cond, transfers, uses in rows:
        rng = rng_for(seed, 'hh-obj-step', oid, year)
        old_owner = owner
        inherited = False
        if owner is not None:
            alive = db.execute('SELECT 1 FROM people WHERE id=? AND death IS NULL', (owner,)).fetchone()
            if not alive:
                heir = db.execute(
                    'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY birth DESC,id LIMIT 1',
                    (site,),
                ).fetchone()
                owner = heir[0] if heir else None
                transfers += 1
                inherited = True

        new_cond = max(0, cond - (1 + rng.randrange(3)))
        used = rng.randrange(100) < 42
        if used:
            uses += 1
        repaired = new_cond < 40 and rng.randrange(100) < 35
        if repaired:
            new_cond = min(100, new_cond + 25)

        if new_cond == 0:
            status = 'broken'
        elif (year - made_yr) >= 25 or transfers >= 1:
            status = 'heirloom'
        elif new_cond < 45:
            status = 'worn'
        else:
            status = 'kept'
        db.execute(
            '''UPDATE everyday_ritual_objects
               SET owner_person=?,condition=?,transfers_total=?,ritual_uses=?,status=?
               WHERE id=?''',
            (owner, new_cond, transfers, uses, status, oid),
        )
        if inherited:
            _event(db, oid, year, 'inherited', cond, new_cond,
                   f'Inherited after owner #{old_owner} died.', old_owner, owner)
        if used:
            _event(db, oid, year, 'used', cond, new_cond, 'Recorded household or ritual use.', owner, owner)
        if repaired:
            _event(db, oid, year, 'repaired', cond, new_cond, 'Local repair restored worn condition.', owner, owner)
        if status == 'broken':
            _event(db, oid, year, 'broken', cond, 0, 'Object failed from accumulated wear.', owner, owner)


def step(world, year):
    if not rules.get(world.db, 'ordinary-objects-enabled'):
        return
    step_objects(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for oid, site, owner, kind, yr, cond, trans, uses, status in page_rows(
        db,
        '''SELECT id,settlement,owner_person,object_kind,made_year,condition,
                  transfers_total,ritual_uses,status
           FROM everyday_ritual_objects ORDER BY transfers_total DESC,ritual_uses DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Object #{oid} {kind} [{status}] site #{site} owner #{owner or "-"} '
            f'| cond {cond}% | {trans} xfers, {uses} uses | made {yr}'
        )
        history = db.execute('''SELECT year,kind,detail FROM everyday_object_events
                                WHERE object_id=? ORDER BY year DESC,id DESC LIMIT 2''', (oid,)).fetchall()
        for event_year, kind, detail in history:
            print(f'  {event_year} {kind}: {detail}')
