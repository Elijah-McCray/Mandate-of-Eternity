"""Ancestral legacies, hereditary blessings/curses and multi-generation expression.

Implements Sections 049 and 075 of the Mandate of Eternity specification:
- Founder-linked family legacies (blessings, dormant aptitudes, or mild curses)
- Multi-generation inheritance across biological descendants
- Expression triggers tied to age, cultivation realm, and lineage maintenance
- Shrine upkeep affecting blessing continuity and curse mitigation
- Paginated observer queries for legacies and descendant expressions
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE ancestral_legacies(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    founder INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    polarity TEXT NOT NULL CHECK(polarity IN ('blessing','trait','curse')),
    aspect TEXT NOT NULL CHECK(aspect IN (
        'longevity','clarity','vigor','temper','fortune','frail_meridian'
    )),
    strength INTEGER NOT NULL CHECK(strength BETWEEN 1 AND 20),
    shrine_condition INTEGER NOT NULL DEFAULT 80 CHECK(shrine_condition BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','dormant','faded'))
);
CREATE INDEX legacies_by_site ON ancestral_legacies(settlement,status,id);
CREATE TABLE legacy_expressions(
    legacy INTEGER NOT NULL REFERENCES ancestral_legacies(id),
    person INTEGER NOT NULL REFERENCES people(id),
    generation INTEGER NOT NULL CHECK(generation>=1),
    expressed_year INTEGER NOT NULL,
    effect_applied INTEGER NOT NULL,
    note TEXT NOT NULL,
    PRIMARY KEY(legacy,person)
);
CREATE INDEX legacy_expr_by_person ON legacy_expressions(person,expressed_year DESC);
"""


@dataclass(frozen=True)
class LegacySpec:
    """Legacy spec data and behavior."""
    prefix: str
    polarity: str
    aspect: str
    strength: int


LEGACY_SPECS = (
    LegacySpec('Quiet Pulse', 'blessing', 'longevity', 8),
    LegacySpec('Clear Mirror', 'blessing', 'clarity', 6),
    LegacySpec('Iron Step', 'trait', 'vigor', 5),
    LegacySpec('Restless Hearth', 'curse', 'temper', 4),
    LegacySpec('Autumn Cloud', 'blessing', 'fortune', 5),
    LegacySpec('Thin Channel', 'curse', 'frail_meridian', 4),
)


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def found_legacies(db, year, seed):
    """Establish enduring legacies from high-realm or notable ancestral figures."""
    founders = db.execute(
        '''SELECT
            id,
            name,
            home,
            realm
        FROM people
           WHERE home IS NOT NULL AND realm>=2
             AND NOT EXISTS (SELECT 1 FROM ancestral_legacies l WHERE l.founder=people.id)
           ORDER BY realm DESC,id LIMIT 8'''
    ).fetchall()
    created = 0
    for fid, fname, site, realm in founders:
        rng = rng_for(seed, 'legacy-found', fid, year)
        if rng.randrange(100) >= 10:
            continue
        spec = LEGACY_SPECS[rng.randrange(len(LEGACY_SPECS))]
        lname = f'{spec.prefix} of {fname} (#{fid})'
        if db.execute('SELECT 1 FROM ancestral_legacies WHERE name=?', (lname,)).fetchone():
            continue
        strength = min(20, spec.strength + realm)
        lid = db.execute(
            '''INSERT INTO ancestral_legacies
            (name,founder,settlement,founded_year,polarity,aspect,strength,shrine_condition,status)
            VALUES(?,?,?,?,?,?,?,85,'active')''',
            (lname, fid, site, year, spec.polarity, spec.aspect, strength),
        ).lastrowid
        record(db, year, 'ancestral_legacy_founded', fid,
               f'Founded {spec.polarity} legacy {lname} (#{lid})')
        created += 1
    return created


def express_and_maintain(db, year, seed):
    """Maintain legacy shrines and express inherited traits/blessings/curses in descendants."""
    legacies = db.execute(
        '''SELECT
            id,
            name,
            founder,
            settlement,
            polarity,
            aspect,
            strength,
            shrine_condition,
            status
        FROM ancestral_legacies WHERE status IN ('active','dormant') ORDER BY id'''
    ).fetchall()
    expressed = 0
    for lid, lname, founder, site, polarity, aspect, strength, shrine, status in legacies:
        paid = bool(db.execute(
            'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=25',
            (site,),
        ).rowcount)
        new_shrine = min(100, shrine + 2) if paid else max(0, shrine - 3)
        new_status = 'faded' if new_shrine == 0 else ('dormant' if new_shrine < 25 else 'active')
        db.execute(
            'UPDATE ancestral_legacies SET shrine_condition=?,status=? WHERE id=?',
            (new_shrine, new_status, lid),
        )
        if new_status != 'active':
            continue
        children = db.execute(
            '''SELECT
                id,
                birth,
                realm
            FROM people
               WHERE death IS NULL AND (mother=? OR father=?)
                 AND ?-birth>=14
                 AND NOT EXISTS (SELECT 1 FROM legacy_expressions e WHERE e.legacy=? AND e.person=people.id)
               ORDER BY id LIMIT 6''',
            (founder, founder, year, lid),
        ).fetchall()
        for pid, _birth, realm in children:
            rng = rng_for(seed, 'legacy-expr', lid, pid, year)
            if rng.randrange(100) >= 35:
                continue
            eff = strength if polarity == 'blessing' else (
                strength // 2 if polarity == 'trait' else -strength)
            note = f'Inherited {polarity} ({aspect}) from {lname}'
            db.execute(
                '''INSERT OR IGNORE INTO legacy_expressions
                   (legacy,person,generation,expressed_year,effect_applied,note)
                   VALUES(?,?,1,?,?,?)''',
                (lid, pid, year, eff, note),
            )
            if aspect == 'longevity' and eff > 0:
                db.execute('UPDATE people SET lifespan=lifespan+? WHERE id=?', (eff, pid))
                from mandate_sim.runtime import scheduler
                scheduler.reconcile_natural_deaths(db, scheduler.year_tick(year))
            elif aspect == 'clarity' and eff > 0 and realm < 10:
                db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10', (eff, pid))
            elif aspect == 'frail_meridian' and eff < 0 and _table_exists(db, 'cultivation_foundations'):
                db.execute(
                    'UPDATE cultivation_foundations SET strain=min(100,strain+?) WHERE person=?',
                    (-eff, pid),
                )
            expressed += 1
    return expressed


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'ancestral-legacies-enabled'):
        return
    seed = int(world.meta('seed'))
    found_legacies(world.db, year, seed)
    express_and_maintain(world.db, year, seed)


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,name,polarity,aspect,strength,shrine_condition,status,founded_year
                 FROM ancestral_legacies WHERE settlement=? ORDER BY id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,name,polarity,aspect,strength,shrine_condition,status,founded_year
                 FROM ancestral_legacies ORDER BY id DESC'''
        args = ()
    for lid, name, pol, aspect, strength, shrine, status, yr in page_rows(db, sql, args, page):
        print(
            f'#{lid} {name} [{status}] ({pol}:{aspect} {strength}) '
            f'| shrine {shrine}% | yr {yr}'
        )
