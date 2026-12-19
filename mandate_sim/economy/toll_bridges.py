"""Toll bridges, ferry crossings, structural wear, and transit fee collections.

Implements Sections 024, 055, and 060 of the Mandate of Eternity specification:
- Constructed timber or stone toll bridges linking neighboring settlements
- Traffic counts, toll revenues, structural wear, and repair expenditures
- Synergy with river flood crests accelerating bridge wear during severe events
- Paginated observer inspection for toll bridges
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE toll_bridges(
    id INTEGER PRIMARY KEY,
    first_site INTEGER NOT NULL REFERENCES settlements(id),
    second_site INTEGER NOT NULL REFERENCES settlements(id),
    built_year INTEGER NOT NULL,
    material TEXT NOT NULL CHECK(material IN ('timber','stone','iron_chain')),
    condition INTEGER NOT NULL DEFAULT 92 CHECK(condition BETWEEN 0 AND 100),
    toll_rate INTEGER NOT NULL DEFAULT 1 CHECK(toll_rate BETWEEN 0 AND 5),
    revenue_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('open','restricted','closed')),
    UNIQUE(first_site,second_site),
    CHECK(first_site<second_site)
);
"""

MATERIALS = ('timber', 'stone', 'iron_chain')


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _recent_flood_wear(db, a, b, year):
    """Recent flood wear.

    Parameters: db, a, b, year.
    """
    if not _has_table(db, 'river_flood_events'):
        return 0
    row = db.execute(
        '''SELECT coalesce(max(crest_level),0) FROM river_flood_events
           WHERE year=? AND settlement IN (?,?)''',
        (year, a, b),
    ).fetchone()
    crest = row[0] if row else 0
    return crest * 3 if crest >= 3 else 0


def step_bridges(db, year, seed):
    """Build toll bridges between neighboring settlements and collect annual tolls."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    ids = [s[0] for s in sites]
    for i in range(len(ids) - 1):
        a, b = ids[i], ids[i + 1]
        if a >= b:
            continue
        if db.execute(
            'SELECT 1 FROM toll_bridges WHERE first_site=? AND second_site=?', (a, b)
        ).fetchone():
            continue
        rng = rng_for(seed, 'toll-bridge-new', a, b, year)
        if rng.randrange(100) < 22 and db.execute(
            'UPDATE settlement_economy SET treasury=treasury-10 WHERE settlement=? AND treasury>=24',
            (a,),
        ).rowcount:
            mat = MATERIALS[rng.randrange(len(MATERIALS))]
            db.execute(
                '''INSERT OR IGNORE INTO toll_bridges
                   (first_site,second_site,built_year,material,condition,toll_rate,status)
                   VALUES(?,?,?,?,92,1,'open')''',
                (a, b, year, mat),
            )

    rows = db.execute(
        '''SELECT
            id,
            first_site,
            second_site,
            material,
            condition,
            toll_rate,
            revenue_total
        FROM toll_bridges ORDER BY id'''
    ).fetchall()
    for bid, a, b, mat, cond, toll, rev_total in rows:
        rng = rng_for(seed, 'toll-bridge-step', bid, year)
        base_wear = 2 if mat == 'stone' else (3 if mat == 'iron_chain' else 5)
        wear = base_wear + rng.randrange(3) + _recent_flood_wear(db, a, b, year)
        new_cond = max(0, cond - wear)
        if new_cond < 50 and db.execute(
            'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=15',
            (a,),
        ).rowcount:
            new_cond = min(100, new_cond + 28)

        if new_cond >= 35:
            rev = max(1, toll * (1 + rng.randrange(2)))
            rev_total += rev
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (rev, a),
            )
        status = 'closed' if new_cond == 0 else ('restricted' if new_cond < 35 else 'open')
        db.execute(
            'UPDATE toll_bridges SET condition=?,revenue_total=?,status=? WHERE id=?',
            (new_cond, rev_total, status, bid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'toll-bridges-enabled'):
        return
    step_bridges(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for bid, a, b, yr, mat, cond, toll, rev, status in page_rows(
        db,
        '''SELECT id,first_site,second_site,built_year,material,condition,toll_rate,revenue_total,status
           FROM toll_bridges ORDER BY revenue_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Bridge #{bid} #{a}-#{b} {mat} [{status}] | cond {cond}% '
            f'| toll {toll}, rev {rev} | built {yr}'
        )
