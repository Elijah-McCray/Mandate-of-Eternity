"""Managed timber yards, seasoning sheds, and sustainable forestry reserves.

Implements Sections 021, 055, and 101 of the Mandate of Eternity specification:
- Settlement timber yards harvesting and seasoning construction lumber
- Timber reserve tracking, replanting recovery, and overcutting depletion
- Revenue contribution and local quality tracking
- Paginated observer inspection for timber yards and output logs
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.economy import material_provenance
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE timber_yards(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    timber_kind TEXT NOT NULL CHECK(timber_kind IN ('cedar','pine','bamboo','ironwood','cypress')),
    grove_reserve INTEGER NOT NULL DEFAULT 80 CHECK(grove_reserve BETWEEN 0 AND 100),
    seasoning_quality INTEGER NOT NULL DEFAULT 60 CHECK(seasoning_quality BETWEEN 10 AND 100),
    loads_total INTEGER NOT NULL DEFAULT 0,
    replanted_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','replanting','depleted','closed'))
);
"""

TIMBER_KINDS = ('cedar', 'pine', 'bamboo', 'ironwood', 'cypress')


def step_yards(db, year, seed):
    """Open settlement timber yards and cycle annual logging and replanting."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=75 AND e.treasury>=22
             AND NOT EXISTS (SELECT 1 FROM timber_yards t WHERE t.settlement=s.id)
           ORDER BY s.population DESC,s.id'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'timber-yard-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        kind = TIMBER_KINDS[rng.randrange(len(TIMBER_KINDS))]
        db.execute(
            '''INSERT OR IGNORE INTO timber_yards
               (settlement,opened_year,timber_kind,grove_reserve,seasoning_quality,status)
               VALUES(?,?,?,80,60,'active')''',
            (site, year, kind),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            grove_reserve,
            seasoning_quality,
            loads_total,
            replanted_total,
            status
        FROM timber_yards WHERE status<>'closed' ORDER BY id'''
    ).fetchall()
    for yid, site, reserve, qual, loads, replanted, status in rows:
        if material_provenance.output_recorded(db,'timber_yards',yid,year):
            continue
        rng = rng_for(seed, 'timber-yard-step', yid, year)
        if status in ('replanting', 'depleted'):
            paid = bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                    (site,),
                ).rowcount
            )
            gain = 8 + (4 if paid else 0)
            new_res = min(100, reserve + gain)
            replanted += 1
            new_status = 'active' if new_res >= 60 else (
                'replanting' if new_res >= 20 else 'depleted')
            db.execute(
                '''UPDATE timber_yards SET grove_reserve=?,replanted_total=?,status=?
                   WHERE id=?''',
                (new_res, replanted, new_status, yid),
            )
            material_provenance.record_output(db,'timber_yards',yid,site,year,'timber',qual,0,detail='Replanting and grove recovery')
            continue

        cut = min(reserve,4 + rng.randrange(6))
        new_res = max(0, reserve - cut)
        loads += int(cut>0)
        qual = max(10, min(100, qual + (1 if rng.randrange(100) < 30 else 0)))
        rev = (2 + int(qual >= 75)) if cut else 0
        db.execute(
            'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
            (rev, site),
        )
        if rng.randrange(100) < 35:
            new_res = min(100, new_res + 5)
            replanted += 1
        if new_res == 0:
            new_status = 'depleted'
        elif new_res < 30:
            new_status = 'replanting'
        else:
            new_status = 'active'
        db.execute(
            '''UPDATE timber_yards
               SET grove_reserve=?,seasoning_quality=?,loads_total=?,replanted_total=?,status=?
               WHERE id=?''',
            (new_res, qual, loads, replanted, new_status, yid),
        )
        material_provenance.record_output(db,'timber_yards',yid,site,year,'timber',qual,cut,detail='Seasoned lumber from actual grove depletion')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'timber-yards-enabled'):
        return
    step_yards(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for yid, site, yr, kind, res, qual, loads, repl, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,timber_kind,grove_reserve,seasoning_quality,
                  loads_total,replanted_total,status
           FROM timber_yards ORDER BY loads_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Timber #{yid} site #{site} {kind} [{status}] | reserve {res}% Q{qual} '
            f'| {loads} loads, {repl} replanted | opened {yr}'
        )
