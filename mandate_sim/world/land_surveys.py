"""Cadastral land surveys, parcel boundaries, and arable grading records.

Implements Sections 026, 054, and 066 of the Mandate of Eternity specification:
- Periodic settlement land surveys grading arable, pasture, terrace, and timber plots
- Survey accuracy improved by paper/ink supply when local paper mills exist
- Erosion/reclamation adjustments affecting parcel quality over decades
- Paginated observer inspection for cadastral land surveys
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE land_surveys(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    parcels_mapped INTEGER NOT NULL CHECK(parcels_mapped>0),
    arable_grade INTEGER NOT NULL DEFAULT 60 CHECK(arable_grade BETWEEN 0 AND 100),
    disputed_parcels INTEGER NOT NULL DEFAULT 0 CHECK(disputed_parcels>=0),
    accuracy INTEGER NOT NULL DEFAULT 75 CHECK(accuracy BETWEEN 20 AND 100),
    status TEXT NOT NULL CHECK(status IN ('current','contested','superseded'))
);
CREATE INDEX land_surveys_by_site ON land_surveys(settlement,year DESC,id DESC);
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


def _mill_accuracy(db, settlement):
    """Mill accuracy.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'paper_mills'):
        return 0
    row = db.execute(
        "SELECT quality FROM paper_mills WHERE settlement=? AND status='active'",
        (settlement,),
    ).fetchone()
    return 8 if (row and row[0] >= 65) else (4 if row else 0)


def step_surveys(db, year, seed):
    """Conduct periodic cadastral surveys and supersede older records."""
    if year % 4 != 0:
        return
    sites = db.execute(
        '''SELECT
            s.id,
            s.population,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=50 ORDER BY s.id'''
    ).fetchall()
    for site, pop, treas in sites:
        rng = rng_for(seed, 'land-survey', site, year)
        if rng.randrange(100) >= 45:
            continue
        paid = bool(
            treas >= 14 and
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        parcels = max(8, min(180, pop // 3))
        grade = max(20, min(95, 50 + rng.randrange(36)))
        accuracy = max(20, min(100, (74 if paid else 55) +
                       rng.randrange(18) + _mill_accuracy(db, site)))
        disputed = rng.randrange(4) if accuracy < 80 else 0
        status = 'contested' if disputed >= 2 else 'current'
        db.execute(
            "UPDATE land_surveys SET status='superseded' WHERE settlement=? AND status IN ('current','contested')",
            (site,),
        )
        db.execute(
            '''INSERT INTO land_surveys(settlement,year,parcels_mapped,arable_grade,disputed_parcels,accuracy,status)
               VALUES(?,?,?,?,?,?,?)''',
            (site, year, parcels, grade, disputed, accuracy, status),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'land-surveys-enabled'):
        return
    step_surveys(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for sid, site, yr, parcels, grade, disp, acc, status in page_rows(
        db,
        '''SELECT id,settlement,year,parcels_mapped,arable_grade,disputed_parcels,accuracy,status
           FROM land_surveys ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Survey #{sid} site #{site} yr {yr} [{status}] | {parcels} parcels '
            f'| grade {grade}% acc {acc}% | {disp} disputed'
        )
