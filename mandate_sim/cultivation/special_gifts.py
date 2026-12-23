"""Innate supernatural gifts, awakening triggers and developmental stages.

Implements Sections 014, 041 and 049 of the Mandate of Eternity specification:
- Rare innate gifts (spirit_sight, calm_heart, herb_sense, keen_ear, iron_bone, flame_touch)
- Dormant -> awakened -> mature progression driven by age, practice, and strain
- Modest, bounded cultivation/reputation synergies
- Paginated observer queries for gifts and development milestones
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE innate_gifts(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL UNIQUE REFERENCES people(id),
    gift TEXT NOT NULL CHECK(gift IN (
        'spirit_sight','calm_heart','herb_sense','keen_ear','iron_bone','flame_touch'
    )),
    stage TEXT NOT NULL CHECK(stage IN ('dormant','awakened','mature')),
    expression INTEGER NOT NULL CHECK(expression BETWEEN 1 AND 100),
    discovered_year INTEGER NOT NULL,
    matured_year INTEGER
);
CREATE INDEX innate_gifts_by_stage ON innate_gifts(stage,gift,id DESC);
CREATE TABLE gift_milestones(
    id INTEGER PRIMARY KEY,
    gift_id INTEGER NOT NULL REFERENCES innate_gifts(id),
    year INTEGER NOT NULL,
    old_stage TEXT NOT NULL,
    new_stage TEXT NOT NULL,
    expression INTEGER NOT NULL,
    note TEXT NOT NULL
);
CREATE INDEX gift_milestones_by_id ON gift_milestones(gift_id,year DESC);
"""

GIFTS = ('spirit_sight', 'calm_heart', 'herb_sense', 'keen_ear', 'iron_bone', 'flame_touch')


def discover_and_grow(db, year, seed):
    """Discover rare dormant gifts in youths and mature active gifts through life and practice."""
    youths = db.execute(
        '''SELECT
            id,
            home,
            comprehension,
            realm
        FROM people
           WHERE death IS NULL AND ?-birth BETWEEN 10 AND 24
             AND NOT EXISTS (SELECT 1 FROM innate_gifts g WHERE g.person=people.id)
           ORDER BY id LIMIT 20''',
        (year,),
    ).fetchall()
    for pid, _site, comp, realm in youths:
        rng = rng_for(seed, 'gift-disc', pid, year)
        if rng.randrange(100) >= 8:
            continue
        gift = GIFTS[rng.randrange(len(GIFTS))]
        expr = max(10, min(40, 12 + comp // 5 + realm * 5))
        db.execute(
            '''INSERT OR IGNORE INTO innate_gifts
               (person,gift,stage,expression,discovered_year)
               VALUES(?,?,'dormant',?,?)''',
            (pid, gift, expr, year),
        )

    existing = db.execute(
        '''SELECT
            g.id,
            g.person,
            g.gift,
            g.stage,
            g.expression,
            p.death,
            p.realm,
            p.birth
        FROM innate_gifts g JOIN people p ON p.id=g.person
           WHERE g.stage<>'mature' ORDER BY g.id LIMIT 30'''
    ).fetchall()
    for gid, pid, gift, stage, expr, death, realm, birth in existing:
        if death is not None:
            continue
        rng = rng_for(seed, 'gift-grow', gid, year)
        gain = 2 + realm * 2 + rng.randrange(4)
        new_expr = min(100, expr + gain)
        new_stage = stage
        if stage == 'dormant' and (new_expr >= 40 or (year - birth >= 18 and realm >= 1)):
            new_stage = 'awakened'
        elif stage == 'awakened' and new_expr >= 80:
            new_stage = 'mature'
        db.execute(
            '''UPDATE innate_gifts SET stage=?,expression=?,
               matured_year=CASE WHEN ?='mature' THEN ? ELSE matured_year END
               WHERE id=?''',
            (new_stage, new_expr, new_stage, year, gid),
        )
        if new_stage != stage:
            db.execute(
                '''INSERT INTO gift_milestones(gift_id,year,old_stage,new_stage,expression,note)
                   VALUES(?,?,?,?,?,?)''',
                (gid, year, stage, new_stage, new_expr, f'{gift} transitioned to {new_stage}'),
            )
            record(db, year, 'gift_' + new_stage, pid,
                   f'Innate gift {gift} reached {new_stage} stage ({new_expr}%)')
            if new_stage == 'mature' and realm < 10:
                db.execute('UPDATE people SET progress=progress+5 WHERE id=? AND realm<10', (pid,))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'special-gifts-enabled'):
        return
    discover_and_grow(world.db, year, int(world.meta('seed')))


def inspect(db, stage=None, page=1):
    """Inspect.

    Parameters: db, stage, page.
    """
    if stage:
        sql = '''SELECT id,person,gift,stage,expression,discovered_year,matured_year
                 FROM innate_gifts WHERE stage=? ORDER BY expression DESC,id DESC'''
        args = (stage,)
    else:
        sql = '''SELECT id,person,gift,stage,expression,discovered_year,matured_year
                 FROM innate_gifts ORDER BY expression DESC,id DESC'''
        args = ()
    for gid, pid, gift, st, expr, dyr, myr in page_rows(db, sql, args, page):
        tail = f' matured {myr}' if myr is not None else ''
        print(f'#{gid} person #{pid} | {gift} [{st}] | expr {expr}% | found {dyr}{tail}')
