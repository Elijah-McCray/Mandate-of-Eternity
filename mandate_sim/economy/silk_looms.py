"""Silk looms, brocade houses, and fine-cloth trade workshops.

Implements Sections 021, 055, and 100 of the Mandate of Eternity specification:
- Settlement silk-weaving workshops producing damask, gauze, brocade, or spirit-silk
- Synergy with local dye works for higher cloth value and quality
- Loom condition maintenance, annual bolts woven, and revenue tracking
- Paginated observer inspection for silk looms
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.economy import material_provenance
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE silk_looms(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    weave TEXT NOT NULL CHECK(weave IN ('plain_silk','gauze','damask','brocade','spirit_silk')),
    fineness INTEGER NOT NULL DEFAULT 60 CHECK(fineness BETWEEN 10 AND 100),
    condition INTEGER NOT NULL DEFAULT 88 CHECK(condition BETWEEN 0 AND 100),
    bolts_woven INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','worn','closed'))
);
"""

WEAVES = ('plain_silk', 'gauze', 'damask', 'brocade', 'spirit_silk')


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _dye_bonus(db, settlement):
    """Dye bonus.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'dye_works'):
        return 0
    row = db.execute(
        "SELECT fastness FROM dye_works WHERE settlement=? AND status='active'",
        (settlement,),
    ).fetchone()
    return 1 if (row and row[0] >= 60) else 0


def step_looms(db, year, seed):
    """Open settlement silk looms and weave annual bolts of cloth."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=80 AND e.treasury>=24
             AND NOT EXISTS (SELECT 1 FROM silk_looms l WHERE l.settlement=s.id)
           ORDER BY s.population DESC,s.id'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'silk-loom-new', site, year)
        if rng.randrange(100) >= 22:
            continue
        weave = WEAVES[rng.randrange(len(WEAVES))]
        db.execute(
            '''INSERT OR IGNORE INTO silk_looms
               (settlement,opened_year,weave,fineness,condition,status)
               VALUES(?,?,?,60,88,'active')''',
            (site, year, weave),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            fineness,
            condition,
            bolts_woven
        FROM silk_looms WHERE status<>'closed' ORDER BY id'''
    ).fetchall()
    for lid, site, fine, cond, bolts in rows:
        if material_provenance.output_recorded(db,'silk_looms',lid,year):
            continue
        rng = rng_for(seed, 'silk-loom-step', lid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        new_cond = max(0, min(100, cond + (2 if paid else -4)))
        output=0
        if new_cond >= 30:
            dye = _dye_bonus(db, site)
            bolts += 1
            output=1
            fine = max(10, min(100, fine + int(rng.randrange(100) < (24 + dye * 14))))
            rev = 2 + int(fine >= 75) + dye
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (rev, site),
            )
        status = 'closed' if new_cond == 0 else ('worn' if new_cond < 35 else 'active')
        db.execute(
            'UPDATE silk_looms SET fineness=?,condition=?,bolts_woven=?,status=? WHERE id=?',
            (fine, new_cond, bolts, status, lid),
        )
        material_provenance.record_output(db,'silk_looms',lid,site,year,'silk',fine,output,detail='Actual finished bolt')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'silk-looms-enabled'):
        return
    step_looms(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for lid, site, yr, weave, fine, cond, bolts, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,weave,fineness,condition,bolts_woven,status
           FROM silk_looms ORDER BY bolts_woven DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Loom #{lid} site #{site} {weave} [{status}] | fine {fine}% cond {cond}% '
            f'| {bolts} bolts | opened {yr}'
        )
