"""Dedicated alchemy pill furnaces, firing logs, and grade tracking.

Implements Sections 043, 055, and 090 of the Mandate of Eternity specification:
- Sect and workshop pill furnaces of bronze, iron, jade, or earthen clay
- Synergy with local herb gardens for higher batch success rates
- Heat control, furnace wear, residue buildup, and cooling/maintenance cycles
- Paginated observer inspection for pill furnaces
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE pill_furnaces(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    organization INTEGER REFERENCES organizations(id),
    cast_year INTEGER NOT NULL,
    material TEXT NOT NULL CHECK(material IN ('bronze','iron','jade','clay','star_copper')),
    heat_control INTEGER NOT NULL DEFAULT 60 CHECK(heat_control BETWEEN 0 AND 100),
    integrity INTEGER NOT NULL DEFAULT 92 CHECK(integrity BETWEEN 0 AND 100),
    batches_succeeded INTEGER NOT NULL DEFAULT 0,
    batches_failed INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('ready','cooling','cracked','retired'))
);
CREATE INDEX pill_furnaces_by_site ON pill_furnaces(settlement,status,id DESC);
"""

MATERIALS = ('bronze', 'iron', 'jade', 'clay', 'star_copper')


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _herb_bonus(db, settlement):
    """Herb bonus.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'herb_gardens'):
        return 0
    row = db.execute(
        '''SELECT coalesce(sum(plots),0) FROM herb_gardens
           WHERE settlement=? AND status IN ('thriving','active')''',
        (settlement,),
    ).fetchone()
    return 10 if (row and row[0] >= 5) else (5 if (row and row[0] >= 1) else 0)


def step_furnaces(db, year, seed):
    """Commission alchemy pill furnaces and run annual firing batches."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=70 AND e.treasury>=26
             AND (SELECT count(*) FROM pill_furnaces f
                  WHERE f.settlement=s.id AND f.status<>'retired')<2
           ORDER BY s.qi DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'pill-furnace-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        org = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site,),
        ).fetchone()
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-12 WHERE settlement=? AND treasury>=26',
            (site,),
        ).rowcount:
            mat = MATERIALS[rng.randrange(len(MATERIALS))]
            db.execute(
                '''INSERT INTO pill_furnaces
                   (settlement,organization,cast_year,material,heat_control,integrity,status)
                   VALUES(?,?,?,?,60,92,'ready')''',
                (site, org[0] if org else None, year, mat),
            )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            heat_control,
            integrity,
            batches_succeeded,
            batches_failed,
            status
        FROM pill_furnaces WHERE status<>'retired' ORDER BY id'''
    ).fetchall()
    for fid, site, heat, integ, ok, fail, status in rows:
        rng = rng_for(seed, 'pill-furnace-step', fid, year)
        if status == 'cooling':
            paid = bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                    (site,),
                ).rowcount
            )
            new_integ = min(100, integ + (16 if paid else 6))
            new_status = 'ready' if new_integ >= 60 else 'cracked'
            db.execute(
                'UPDATE pill_furnaces SET integrity=?,status=? WHERE id=?',
                (new_integ, new_status, fid),
            )
            continue

        chance = min(92, 42 + heat // 3 + _herb_bonus(db, site))
        if rng.randrange(100) < chance:
            ok += 1
            heat = min(100, heat + int(rng.randrange(100) < 35))
            new_integ = max(0, integ - 4)
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+2 WHERE settlement=?',
                (site,),
            )
        else:
            fail += 1
            new_integ = max(0, integ - 9)

        if new_integ == 0:
            new_status = 'retired'
        elif new_integ < 28:
            new_status = 'cooling'
        elif new_integ < 50:
            new_status = 'cracked'
        else:
            new_status = 'ready'
        db.execute(
            '''UPDATE pill_furnaces
               SET heat_control=?,integrity=?,batches_succeeded=?,batches_failed=?,status=?
               WHERE id=?''',
            (heat, new_integ, ok, fail, new_status, fid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'pill-furnaces-enabled'):
        return
    step_furnaces(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for fid, site, oid, yr, mat, heat, integ, ok, fail, status in page_rows(
        db,
        '''SELECT id,settlement,organization,cast_year,material,heat_control,
                  integrity,batches_succeeded,batches_failed,status
           FROM pill_furnaces ORDER BY batches_succeeded DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Furnace #{fid} site #{site} org #{oid or "-"} {mat} [{status}] '
            f'| heat {heat}% integ {integ}% | {ok} ok / {fail} fail | cast {yr}'
        )
