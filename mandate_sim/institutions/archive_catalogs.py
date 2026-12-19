"""Indexed archive catalogs, shelf inventories, and recataloging audits.

Implements Sections 033, 056, and 102 of the Mandate of Eternity specification:
- Settlement and sect archive catalogs tracking shelf slots and indexed volumes
- Paper/ink supply synergy with local paper mills for recataloging quality
- Mold/wear decay, loss audits, and preservation status tracking
- Paginated observer inspection for archive catalogs
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE archive_catalogs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    organization INTEGER REFERENCES organizations(id),
    founded_year INTEGER NOT NULL,
    volumes_indexed INTEGER NOT NULL DEFAULT 12 CHECK(volumes_indexed>=0),
    preservation INTEGER NOT NULL DEFAULT 82 CHECK(preservation BETWEEN 0 AND 100),
    accuracy INTEGER NOT NULL DEFAULT 75 CHECK(accuracy BETWEEN 0 AND 100),
    audits_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('curated','worn','disorganized','lost'))
);
CREATE INDEX archive_catalogs_by_site ON archive_catalogs(settlement,status,id DESC);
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


def _stationery_bonus(db, settlement):
    """Stationery bonus.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'paper_mills'):
        return 0
    row = db.execute(
        '''SELECT quality FROM paper_mills
           WHERE settlement=? AND status='active' ''',
        (settlement,),
    ).fetchone()
    return 3 if (row and row[0] >= 65) else (1 if row else 0)


def step_catalogs(db, year, seed):
    """Open archive catalogs and maintain preservation and index accuracy."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=75 AND e.treasury>=24
             AND (SELECT count(*) FROM archive_catalogs c
                  WHERE c.settlement=s.id AND c.status<>'lost')<2
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'arch-cat-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        org = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site,),
        ).fetchone()
        db.execute(
            '''INSERT INTO archive_catalogs
               (settlement,organization,founded_year,volumes_indexed,preservation,accuracy,status)
               VALUES(?,?,?,?,82,75,'curated')''',
            (site, org[0] if org else None, year, 12 + rng.randrange(16)),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            volumes_indexed,
            preservation,
            accuracy,
            audits_total
        FROM archive_catalogs WHERE status<>'lost' ORDER BY id'''
    ).fetchall()
    for cid, site, vols, pres, acc, audits in rows:
        rng = rng_for(seed, 'arch-cat-step', cid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        stat = _stationery_bonus(db, site)
        new_pres = min(100, pres + (2 if paid else -4) + (1 if stat >= 3 else 0))
        new_pres = max(0, new_pres)
        new_vols = vols + (1 if (paid and rng.randrange(100) < 40) else 0)
        if rng.randrange(100) < 25:
            audits += 1
            new_acc = min(100, acc + 4 + stat)
        else:
            new_acc = max(0, acc - (1 if paid else 3))

        if new_pres == 0:
            status = 'lost'
        elif new_pres < 35:
            status = 'worn'
        elif new_acc < 40:
            status = 'disorganized'
        else:
            status = 'curated'
        db.execute(
            '''UPDATE archive_catalogs
               SET volumes_indexed=?,preservation=?,accuracy=?,audits_total=?,status=?
               WHERE id=?''',
            (new_vols, new_pres, new_acc, audits, status, cid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'archive-catalogs-enabled'):
        return
    step_catalogs(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for cid, site, oid, yr, vols, pres, acc, aud, status in page_rows(
        db,
        '''SELECT id,settlement,organization,founded_year,volumes_indexed,
                  preservation,accuracy,audits_total,status
           FROM archive_catalogs ORDER BY volumes_indexed DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Catalog #{cid} site #{site} org #{oid or "-"} [{status}] '
            f'| {vols} vols | pres {pres}% acc {acc}% | {aud} audits | yr {yr}'
        )
