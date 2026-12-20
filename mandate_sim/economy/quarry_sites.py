"""Stone quarry sites, masonry blocks, and reserve depletion tracking.

Implements Sections 021, 055, and 101 of the Mandate of Eternity specification:
- Surveyed limestone, granite, slate, marble, and jadeite quarry sites
- Reserve tracking, safety condition, cut-block output, and revenues
- Depletion and closure when reserves are exhausted
- Paginated observer inspection for stone quarries
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.economy import material_provenance
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE quarry_sites(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    stone_kind TEXT NOT NULL CHECK(stone_kind IN ('limestone','granite','slate','marble','jadeite')),
    reserve INTEGER NOT NULL DEFAULT 85 CHECK(reserve BETWEEN 0 AND 100),
    safety INTEGER NOT NULL DEFAULT 78 CHECK(safety BETWEEN 0 AND 100),
    blocks_cut INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','cautious','depleted','closed'))
);
CREATE TABLE quarry_prospecting_reports(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, stone_kind TEXT NOT NULL,
    estimated_reserve INTEGER NOT NULL CHECK(estimated_reserve BETWEEN 0 AND 100),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    evidence TEXT NOT NULL, opened_quarry INTEGER REFERENCES quarry_sites(id)
);
CREATE INDEX quarry_prospecting_by_site ON quarry_prospecting_reports(settlement,year DESC,id DESC);
CREATE TABLE quarry_extraction_ledger(
    id INTEGER PRIMARY KEY, quarry INTEGER NOT NULL REFERENCES quarry_sites(id), year INTEGER NOT NULL,
    raw_blocks INTEGER NOT NULL CHECK(raw_blocks>=0), usable_blocks INTEGER NOT NULL CHECK(usable_blocks>=0),
    waste_blocks INTEGER NOT NULL CHECK(waste_blocks>=0), maintenance_paid INTEGER NOT NULL CHECK(maintenance_paid>=0),
    physical_value INTEGER NOT NULL CHECK(physical_value>=0), potential_value INTEGER NOT NULL CHECK(potential_value>=0),
    CHECK(usable_blocks+waste_blocks=raw_blocks), UNIQUE(quarry,year)
);
CREATE INDEX quarry_extraction_by_year ON quarry_extraction_ledger(year DESC,quarry);
"""

STONES = ('limestone', 'granite', 'slate', 'marble', 'jadeite')


def step_quarries(db, year, seed):
    """Open stone quarry sites and record annual cutting and safety upkeep."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=70 AND e.treasury>=24
             AND NOT EXISTS (SELECT 1 FROM quarry_sites q WHERE q.settlement=s.id)
           ORDER BY s.population DESC,s.id'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'quarry-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        stone = STONES[rng.randrange(len(STONES))]
        estimate = max(10, min(100, 64 + rng.randrange(37) - 18))
        report = db.execute(
            '''INSERT INTO quarry_prospecting_reports
               (settlement,year,stone_kind,estimated_reserve,confidence,evidence)
               VALUES(?,?,?,?,?,?)''',
            (site, year, stone, estimate, 42 + rng.randrange(39),
             'Surface fracture, exposed strata, and sample-cut observations.'),
        )
        opened = db.execute(
            '''INSERT OR IGNORE INTO quarry_sites
               (settlement,opened_year,stone_kind,reserve,safety,status)
               VALUES(?,?,?,85,78,'active')''',
            (site, year, stone),
        )
        if opened.rowcount:
            db.execute('UPDATE quarry_prospecting_reports SET opened_quarry=? WHERE id=?',
                       (opened.lastrowid, report.lastrowid))

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            reserve,
            safety,
            blocks_cut
        FROM quarry_sites WHERE status NOT IN ('depleted','closed') ORDER BY id'''
    ).fetchall()
    for qid, site, res, safety, blocks in rows:
        if material_provenance.output_recorded(db,'quarry_sites',qid,year):
            continue
        rng = rng_for(seed, 'quarry-step', qid, year)
        cut = min(res,2 + rng.randrange(4))
        new_res = max(0, res - cut)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=15',
                (site,),
            ).rowcount
        )
        new_safety = max(0, min(100, safety + (2 if paid else -5)))
        usable = 0
        if new_safety >= 25:
            # Unsafe sites lose more stone to breakage; that loss is still
            # recorded rather than becoming unaccounted-for production.
            usable = max(0, cut - (1 if new_safety < 45 else 0))
            blocks += usable
            if usable:
                db.execute('UPDATE settlement_economy SET treasury=treasury+2 WHERE settlement=?',(site,))
        raw = cut
        db.execute('''INSERT OR IGNORE INTO quarry_extraction_ledger
                       (quarry,year,raw_blocks,usable_blocks,waste_blocks,maintenance_paid,physical_value,potential_value)
                       VALUES(?,?,?,?,?,?,?,?)''',
                   (qid, year, raw, usable, raw - usable, int(paid), usable * 2,
                    usable * (4 if new_safety >= 70 else 2)))
        if new_res == 0:
            status = 'depleted'
        elif new_safety == 0:
            status = 'closed'
        elif new_safety < 40:
            status = 'cautious'
        else:
            status = 'active'
        db.execute(
            '''UPDATE quarry_sites SET reserve=?,safety=?,blocks_cut=?,status=?
               WHERE id=?''',
            (new_res, new_safety, blocks, status, qid),
        )
        material_provenance.record_output(db,'quarry_sites',qid,site,year,'stone',new_safety,raw,
            other_qty=raw-usable,detail='Usable quarried blocks; other quantity is recorded breakage')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'quarry-sites-enabled'):
        return
    step_quarries(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for qid, site, yr, stone, res, safety, blocks, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,stone_kind,reserve,safety,blocks_cut,status
           FROM quarry_sites ORDER BY blocks_cut DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Quarry #{qid} site #{site} {stone} [{status}] | reserve {res}% safety {safety}% '
            f'| {blocks} blocks | opened {yr}'
        )
    print('Recent extraction accounting (physical stock/value distinct from potential):')
    for qid, year, raw, usable, waste, paid, value, potential in page_rows(
        db, '''SELECT quarry,year,raw_blocks,usable_blocks,waste_blocks,maintenance_paid,
                      physical_value,potential_value FROM quarry_extraction_ledger
               ORDER BY year DESC,id DESC''', (), page
    ):
        print(f'Quarry #{qid} yr {year}: cut {raw}, usable {usable}, waste {waste} | '
              f'maintenance {paid}, physical value {value}, potential {potential}')
