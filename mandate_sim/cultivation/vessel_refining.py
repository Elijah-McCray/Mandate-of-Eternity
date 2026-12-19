"""Cultivation vessel tempering, capacity expansion and wear records.

Implements Sections 040, 042 and 067 of the Mandate of Eternity specification:
- Vessel tempering regimens across five anatomical layers (skin, bone, marrow, dantian, spirit_sea)
- Gradual capacity expansion with bounded strain/wear risks
- Paginated observer inspection for tempered vessels
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tempered_vessels(
    person INTEGER NOT NULL REFERENCES people(id),
    layer TEXT NOT NULL CHECK(layer IN ('skin','bone','marrow','dantian','spirit_sea')),
    capacity INTEGER NOT NULL DEFAULT 10 CHECK(capacity BETWEEN 1 AND 200),
    wear INTEGER NOT NULL DEFAULT 0 CHECK(wear BETWEEN 0 AND 100),
    sessions INTEGER NOT NULL DEFAULT 0,
    last_year INTEGER NOT NULL,
    PRIMARY KEY(person,layer)
);
CREATE INDEX tempered_vessels_by_layer ON tempered_vessels(layer,capacity DESC);
"""

LAYERS = ('skin', 'bone', 'marrow', 'dantian', 'spirit_sea')


def step_tempering(db, year, seed):
    """Run annual bounded vessel tempering for active cultivators."""
    rows = db.execute(
        '''SELECT
            id,
            realm,
            physique,
            bone
        FROM people
           WHERE death IS NULL AND realm>=1
             AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=people.id AND i.resolved IS NULL)
           ORDER BY realm DESC,id LIMIT 20'''
    ).fetchall()
    for pid, realm, phys, bone in rows:
        rng = rng_for(seed, 'vessel-temp', pid, year)
        if rng.randrange(100) >= 35:
            continue
        layer = LAYERS[rng.randrange(len(LAYERS))]
        existing = db.execute(
            'SELECT capacity,wear,sessions FROM tempered_vessels WHERE person=? AND layer=?',
            (pid, layer),
        ).fetchone()
        if existing:
            cap, wear, sess = existing
            if wear >= 70:
                new_wear = max(0, wear - 10)
                new_cap = cap
            else:
                gain = 1 + int(phys >= 3 or bone >= 3) + int(realm >= 2)
                new_cap = min(200, cap + gain)
                new_wear = min(100, wear + 2 + rng.randrange(3))
            db.execute(
                '''UPDATE tempered_vessels SET capacity=?,wear=?,sessions=?,last_year=?
                   WHERE person=? AND layer=?''',
                (new_cap, new_wear, sess + 1, year, pid, layer),
            )
        else:
            init_cap = min(60, 10 + realm * 5 + phys * 2)
            db.execute(
                '''INSERT INTO tempered_vessels(person,layer,capacity,wear,sessions,last_year)
                   VALUES(?,?,?,2,1,?)''',
                (pid, layer, init_cap, year),
            )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'vessel-refining-enabled'):
        return
    step_tempering(world.db, year, int(world.meta('seed')))


def inspect(db, person=None, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if person is not None:
        sql = '''SELECT person,layer,capacity,wear,sessions,last_year
                 FROM tempered_vessels WHERE person=? ORDER BY layer'''
        args = (person,)
    else:
        sql = '''SELECT person,layer,capacity,wear,sessions,last_year
                 FROM tempered_vessels ORDER BY capacity DESC,person'''
        args = ()
    for pid, layer, cap, wear, sess, yr in page_rows(db, sql, args, page):
        print(f'person #{pid} {layer:10s} | cap {cap} | wear {wear}% | {sess} sessions | yr {yr}')
