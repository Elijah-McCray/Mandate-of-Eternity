"""Water-rights courts, sluice allocations, and irrigation dispute settlements.

Implements Sections 028, 054, and 069 of the Mandate of Eternity specification:
- Settlement water courts adjudicating ditch, sluice, mill, and floodgate disputes
- Fairness rating, annual settlements, and drought-year tension handling
- Synergy with irrigation networks for steadier water-allocation demand
- Paginated observer inspection for water courts
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE water_courts(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    fairness INTEGER NOT NULL DEFAULT 70 CHECK(fairness BETWEEN 0 AND 100),
    disputes_settled INTEGER NOT NULL DEFAULT 0,
    disputes_deferred INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','strained','closed'))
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


def _has_irrigation(db, settlement):
    """
     * Has irrigation.
     *
     * Parameters: db, settlement.
    """
    if not _has_table(db, 'irrigation_networks'):
        return False
    return bool(
        db.execute(
            "SELECT 1 FROM irrigation_networks WHERE settlement=? AND status='active' LIMIT 1",
            (settlement,),
        ).fetchone()
    )


def step_courts(db, year, seed):
    """Open local water-rights courts and adjudicate annual canal disputes."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=70
             AND NOT EXISTS (SELECT 1 FROM water_courts w WHERE w.settlement=settlements.id)
           ORDER BY population DESC,id LIMIT 6'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'water-court-new', site, year)
        if rng.randrange(100) >= (30 if _has_irrigation(db, site) else 16):
            continue
        db.execute(
            '''INSERT OR IGNORE INTO water_courts(settlement,opened_year,fairness,status)
               VALUES(?,?,70,'active')''',
            (site, year),
        )

    rows = db.execute(
        '''SELECT id,fairness,disputes_settled,disputes_deferred
           FROM water_courts WHERE status<>'closed' ORDER BY id'''
    ).fetchall()
    for cid, fair, settled, deferred in rows:
        rng = rng_for(seed, 'water-court-step', cid, year)
        if rng.randrange(100) < 62:
            if rng.randrange(100) < (45 + fair // 2):
                settled += 1
                fair = min(100, fair + 2)
            else:
                deferred += 1
                fair = max(0, fair - 4)
        status = 'closed' if fair == 0 else ('strained' if fair < 35 else 'active')
        db.execute(
            '''UPDATE water_courts
               SET fairness=?,disputes_settled=?,disputes_deferred=?,status=?
               WHERE id=?''',
            (fair, settled, deferred, status, cid),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'water-courts-enabled'):
        return
    step_courts(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for cid, site, yr, fair, setl, defd, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,fairness,disputes_settled,disputes_deferred,status
           FROM water_courts ORDER BY disputes_settled DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'WaterCourt #{cid} site #{site} [{status}] | fair {fair}% '
            f'| {setl} settled, {defd} deferred | opened {yr}'
        )
