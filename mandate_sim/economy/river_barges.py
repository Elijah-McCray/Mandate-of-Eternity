"""River barges, dock maintenance and waterway freight runs.

Implements Sections 027, 052 and 106 of the Mandate of Eternity specification:
- River barge fleets anchored at river-valley and wetland settlements
- Annual cargo voyages, hull maintenance, and freight revenue accounting
- Paginated observer inspection for barge fleets
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE river_barges(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    name TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0),
    hull INTEGER NOT NULL DEFAULT 90 CHECK(hull BETWEEN 0 AND 100),
    voyages INTEGER NOT NULL DEFAULT 0,
    revenue_total INTEGER NOT NULL DEFAULT 0,
    built_year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','docked','retired'))
);
CREATE INDEX river_barges_by_site ON river_barges(settlement,status,id DESC);
"""

NAMES = ('Reed Runner', 'Calm Oar', 'Shallow Draft', 'Silver Wake', 'Low Bridge', 'Morning Ferry')


def step_barges(db, year, seed):
    """Build river barges at waterside towns and run annual freight voyages."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.terrain IN ('river valley','wetland') AND s.population>=70 AND e.treasury>=25
             AND (SELECT count(*) FROM river_barges b
                  WHERE b.settlement=s.id AND b.status<>'retired')<3
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'barge-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-12 WHERE settlement=? AND treasury>=25',
            (site,),
        ).rowcount:
            bname = f'{NAMES[rng.randrange(len(NAMES))]} #{year % 100}'
            db.execute(
                '''INSERT INTO river_barges(settlement,name,capacity,hull,built_year,status)
                   VALUES(?,?,12,92,?,'active')''',
                (site, bname, year),
            )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            capacity,
            hull,
            voyages,
            revenue_total
        FROM river_barges WHERE status IN ('active','docked') ORDER BY id'''
    ).fetchall()
    for bid, site, cap, hull, voy, rev in rows:
        rng = rng_for(seed, 'barge-step', bid, year)
        if hull < 30:
            if db.execute(
                'UPDATE settlement_economy SET treasury=treasury-4 WHERE settlement=? AND treasury>=15',
                (site,),
            ).rowcount:
                db.execute("UPDATE river_barges SET hull=?,status='active' WHERE id=?",
                           (min(100, hull + 30), bid))
            else:
                new_hull = max(0, hull - 5)
                st = 'retired' if new_hull == 0 else 'docked'
                db.execute('UPDATE river_barges SET hull=?,status=? WHERE id=?', (new_hull, st, bid))
            continue
        earned = 2 + rng.randrange(4) + cap // 10
        wear = 4 + rng.randrange(5)
        new_hull = max(0, hull - wear)
        db.execute(
            'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
            (earned, site),
        )
        db.execute(
            '''UPDATE river_barges SET hull=?,voyages=?,revenue_total=?,status=? WHERE id=?''',
            (new_hull, voy + 1, rev + earned, 'docked' if new_hull < 30 else 'active', bid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'river-barges-enabled'):
        return
    step_barges(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for bid, site, name, cap, hull, voy, rev, status, yr in page_rows(
        db,
        '''SELECT id,settlement,name,capacity,hull,voyages,revenue_total,status,built_year
           FROM river_barges ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'#{bid} {name} site #{site} [{status}] | cap {cap} hull {hull}% '
            f'| {voy} voyages, rev {rev} | built {yr}'
        )
