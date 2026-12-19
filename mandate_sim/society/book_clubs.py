"""Reading circles and book-copying societies preserving local letters.

Implements Sections 033, 062, and 102 of the Mandate of Eternity specification:
- Informal scholarly circles reading, annotating, and copying rare folios
- Synergy with local paper mills for steadier copying activity
- Paginated observer inspection for reading circles
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE reading_circles(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    members INTEGER NOT NULL DEFAULT 5 CHECK(members>=0),
    folios_copied INTEGER NOT NULL DEFAULT 0,
    activity INTEGER NOT NULL DEFAULT 62 CHECK(activity BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','quiet','disbanded'))
);
"""


def _has_table(db, name):
    """
     * Has table.
     *
     * Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _has_paper_mill(db, settlement):
    """
     * Has paper mill.
     *
     * Parameters: db, settlement.
    """
    if not _has_table(db, 'paper_mills'):
        return False
    return bool(
        db.execute(
            "SELECT 1 FROM paper_mills WHERE settlement=? AND status='active' LIMIT 1",
            (settlement,),
        ).fetchone()
    )


def step_circles(db, year, seed):
    """Form local reading circles and log annual folio-copying sessions."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=65
             AND NOT EXISTS (SELECT 1 FROM reading_circles r WHERE r.settlement=settlements.id)
           ORDER BY population DESC,id LIMIT 8'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'book-club-new', site, year)
        if rng.randrange(100) >= (26 if _has_paper_mill(db, site) else 14):
            continue
        db.execute(
            '''INSERT OR IGNORE INTO reading_circles(settlement,founded_year,members,activity,status)
               VALUES(?,?,5,62,'active')''',
            (site, year),
        )

    rows = db.execute(
        '''SELECT id,settlement,members,folios_copied,activity
           FROM reading_circles WHERE status<>'disbanded' ORDER BY id'''
    ).fetchall()
    for rid, site, members, copied, act in rows:
        rng = rng_for(seed, 'book-club-step', rid, year)
        mill = _has_paper_mill(db, site)
        if rng.randrange(100) < (64 if mill else 46):
            copied += 1 + int(mill and rng.randrange(100) < 40)
            act = min(100, act + 2)
            members = min(24, members + int(rng.randrange(100) < 28))
        else:
            act = max(0, act - 4)
            members = max(0, members - int(rng.randrange(100) < 20))
        status = 'disbanded' if (members == 0 or act == 0) else ('quiet' if act < 35 else 'active')
        db.execute(
            '''UPDATE reading_circles
               SET members=?,folios_copied=?,activity=?,status=?
               WHERE id=?''',
            (members, copied, act, status, rid),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'book-clubs-enabled'):
        return
    step_circles(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for rid, site, yr, mem, copied, act, status in page_rows(
        db,
        '''SELECT id,settlement,founded_year,members,folios_copied,activity,status
           FROM reading_circles ORDER BY folios_copied DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'BookClub #{rid} site #{site} [{status}] | {mem} members '
            f'| act {act}% | {copied} folios copied | yr {yr}'
        )
