"""Sect scriptoria, manuscript copying workshops and durability tracking.

Implements Sections 047, 069 and 102 of the Mandate of Eternity specification:
- Copying workshops run by active sects to duplicate technique manuals
- Paper/coin upkeep, copy quality, scribe attribution, and expiry tracking
- Paginated observer inspection for scriptoria and produced copies
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE sect_scriptoria(
    id INTEGER PRIMARY KEY,
    organization INTEGER NOT NULL UNIQUE REFERENCES organizations(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    copies_made INTEGER NOT NULL DEFAULT 0,
    condition INTEGER NOT NULL DEFAULT 85 CHECK(condition BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','worn','closed'))
);
CREATE TABLE scriptorium_copies(
    id INTEGER PRIMARY KEY,
    scriptorium INTEGER NOT NULL REFERENCES sect_scriptoria(id),
    scribe INTEGER NOT NULL REFERENCES people(id),
    technique INTEGER REFERENCES techniques(id),
    year INTEGER NOT NULL,
    quality INTEGER NOT NULL CHECK(quality BETWEEN 10 AND 100),
    expires_year INTEGER NOT NULL
);
CREATE INDEX scriptorium_copies_by_id ON scriptorium_copies(scriptorium,year DESC,id DESC);
"""


def step_scriptoria(db, year, seed):
    """Open sect scriptoria and produce durable manuscript copies annually."""
    sects = db.execute(
        '''SELECT
            id,
            home
        FROM organizations
           WHERE kind='sect' AND dissolved IS NULL
             AND NOT EXISTS (SELECT 1 FROM sect_scriptoria s WHERE s.organization=organizations.id)
           ORDER BY id LIMIT 6'''
    ).fetchall()
    for oid, site in sects:
        rng = rng_for(seed, 'scriptorium-open', oid, year)
        if rng.randrange(100) >= 22:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO sect_scriptoria(organization,settlement,founded_year,status)
               VALUES(?,?,?,'active')''',
            (oid, site, year),
        )

    rows = db.execute(
        '''SELECT
            s.id,
            s.organization,
            s.settlement,
            s.copies_made,
            s.condition,
            o.dissolved
        FROM sect_scriptoria s JOIN organizations o ON o.id=s.organization
           WHERE s.status IN ('active','worn') ORDER BY s.id'''
    ).fetchall()
    for sid, _oid, site, made, cond, dissolved in rows:
        if dissolved is not None:
            db.execute("UPDATE sect_scriptoria SET status='closed' WHERE id=?", (sid,))
            continue
        rng = rng_for(seed, 'scriptorium-copy', sid, year)
        scribe = db.execute(
            '''SELECT
                p.id,
                p.comprehension
            FROM people p
               WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=18
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (site, year),
        ).fetchone()
        if scribe and rng.randrange(100) < 40 and db.execute(
            'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=15',
            (site,),
        ).rowcount:
            tech = db.execute(
                'SELECT technique FROM knowledge WHERE person=? ORDER BY mastery DESC LIMIT 1',
                (scribe[0],),
            ).fetchone()
            qual = max(25, min(100, 40 + scribe[1] // 2 + rng.randrange(-8, 12)))
            db.execute(
                '''INSERT INTO scriptorium_copies(scriptorium,scribe,technique,year,quality,expires_year)
                   VALUES(?,?,?,?,?,?)''',
                (sid, scribe[0], tech[0] if tech else None, year, qual, year + 25 + qual // 4),
            )
            made += 1
            cond = min(100, cond + 1)
        else:
            cond = max(0, cond - 2)
        new_status = 'closed' if cond == 0 else ('worn' if cond < 35 else 'active')
        db.execute(
            'UPDATE sect_scriptoria SET copies_made=?,condition=?,status=? WHERE id=?',
            (made, cond, new_status, sid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'scriptoria-enabled'):
        return
    step_scriptoria(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for sid, oid, site, yr, made, cond, status in page_rows(
        db,
        '''SELECT id,organization,settlement,founded_year,copies_made,condition,status
           FROM sect_scriptoria ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'Scriptorium #{sid} org #{oid} site #{site} [{status}] '
            f'| cond {cond}% | {made} copies | yr {yr}'
        )
