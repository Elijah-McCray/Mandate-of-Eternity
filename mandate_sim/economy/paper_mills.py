"""Paper mills and ink workshops supporting archives, schools and talismans.

Implements Sections 021, 055 and 102 of the Mandate of Eternity specification:
- Dedicated paper mills and ink workshops producing writing supplies
- Output quality, condition maintenance, and revenue tracking
- Paginated observer inspection for paper and ink workshops
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.economy import material_provenance
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE paper_mills(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    kind TEXT NOT NULL CHECK(kind IN ('bamboo_paper','bark_paper','pine_ink','mixed_stationery')),
    opened_year INTEGER NOT NULL,
    quality INTEGER NOT NULL DEFAULT 55 CHECK(quality BETWEEN 10 AND 100),
    condition INTEGER NOT NULL DEFAULT 88 CHECK(condition BETWEEN 0 AND 100),
    batches_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','worn','closed'))
);
"""

KINDS = ('bamboo_paper', 'bark_paper', 'pine_ink', 'mixed_stationery')


def step_mills(db, year, seed):
    """Open paper/ink mills in settlements and produce annual writing supply batches."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=80 AND e.treasury>=24
             AND NOT EXISTS (SELECT 1 FROM paper_mills p WHERE p.settlement=s.id)
           ORDER BY s.population DESC,s.id'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'paper-mill-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        db.execute(
            '''INSERT OR IGNORE INTO paper_mills(settlement,kind,opened_year,quality,condition,status)
               VALUES(?,?,?,55,88,'active')''',
            (site, kind, year),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            quality,
            condition,
            batches_total,kind
        FROM paper_mills WHERE status IN ('active','worn') ORDER BY id'''
    ).fetchall()
    for mid, site, qual, cond, batches, kind in rows:
        if material_provenance.output_recorded(db,'paper_mills',mid,year):
            continue
        rng = rng_for(seed, 'paper-mill-step', mid, year)
        paid = bool(db.execute(
            'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=15',
            (site,),
        ).rowcount)
        new_cond = min(100, cond + 2) if paid else max(0, cond - 4)
        output=0
        if new_cond >= 30:
            batches += 1
            output=4+new_cond//25
            qual = min(100, qual + int(rng.randrange(100) < 25))
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+2 WHERE settlement=?',
                (site,),
            )
        status = 'closed' if new_cond == 0 else ('worn' if new_cond < 35 else 'active')
        db.execute(
            'UPDATE paper_mills SET quality=?,condition=?,batches_total=?,status=? WHERE id=?',
            (qual, new_cond, batches, status, mid),
        )
        material_provenance.record_output(db,'paper_mills',mid,site,year,'paper',qual,output,
            other_qty=output if kind=='pine_ink' else 0,
            detail='Finished stationery bundles' if kind!='pine_ink' else 'Ink batch outside paper lot catalog')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'paper-mills-enabled'):
        return
    step_mills(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for mid, site, kind, yr, qual, cond, batches, status in page_rows(
        db,
        '''SELECT id,settlement,kind,opened_year,quality,condition,batches_total,status
           FROM paper_mills ORDER BY batches_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Mill #{mid} site #{site} {kind} [{status}] | Q{qual} cond {cond}% '
            f'| {batches} batches | opened {yr}'
        )
