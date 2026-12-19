"""Civic orphan wards, foster placements, schooling links, and endowment funding.

Implements Sections 036, 056, and 064 of the Mandate of Eternity specification:
- Settlement orphan wards caring for unaccompanied children
- Capacity, endowment funding, foster placements, and trade-apprentice graduations
- Synergy with local charity halls for steadier endowment support
- Paginated observer inspection for orphan wards
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE orphan_wards(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    capacity INTEGER NOT NULL DEFAULT 12 CHECK(capacity>0),
    residents INTEGER NOT NULL DEFAULT 0 CHECK(residents>=0),
    care_quality INTEGER NOT NULL DEFAULT 70 CHECK(care_quality BETWEEN 0 AND 100),
    placements_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('open','crowded','strained','closed'))
);
"""


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _charity_support(db, settlement):
    """Charity support.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'charity_halls'):
        return 0
    row = db.execute(
        "SELECT 1 FROM charity_halls WHERE settlement=? AND status='active' LIMIT 1",
        (settlement,),
    ).fetchone()
    return 4 if row else 0


def step_wards(db, year, seed):
    """Open settlement orphan wards and track annual care and foster placements."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=80 AND e.treasury>=22
             AND NOT EXISTS (SELECT 1 FROM orphan_wards w WHERE w.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'orphan-ward-new', site, year)
        if rng.randrange(100) >= 22:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO orphan_wards(settlement,opened_year,capacity,residents,care_quality,status)
               VALUES(?,?,12,2,72,'open')''',
            (site, year),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            capacity,
            residents,
            care_quality,
            placements_total
        FROM orphan_wards WHERE status<>'closed' ORDER BY id'''
    ).fetchall()
    for wid, site, cap, res, care, placed in rows:
        rng = rng_for(seed, 'orphan-ward-step', wid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        charity = _charity_support(db, site)
        intake = rng.randrange(3)
        res = min(cap + 2, res + intake)
        if res > 0 and rng.randrange(100) < 52:
            out = min(res, 1 + rng.randrange(2))
            res -= out
            placed += out
        new_care = max(0, min(100, care + (2 if paid else -5) + charity - (3 if res > cap else 0)))
        if new_care == 0:
            status = 'closed'
        elif new_care < 35:
            status = 'strained'
        elif res > cap:
            status = 'crowded'
        else:
            status = 'open'
        db.execute(
            '''UPDATE orphan_wards
               SET residents=?,care_quality=?,placements_total=?,status=?
               WHERE id=?''',
            (res, new_care, placed, status, wid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'orphan-wards-enabled'):
        return
    step_wards(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for wid, site, yr, cap, res, care, placed, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,capacity,residents,care_quality,placements_total,status
           FROM orphan_wards ORDER BY placements_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Ward #{wid} site #{site} [{status}] | {res}/{cap} wards '
            f'| care {care}% | {placed} placed | opened {yr}'
        )
