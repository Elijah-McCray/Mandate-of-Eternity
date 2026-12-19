"""Surveyed territorial boundary markers and border-dispute tracking.

Implements Sections 026, 052 and 060 of the Mandate of Eternity specification:
- Surveyed boundary stones placed between neighboring settlements
- Condition wear, periodic joint maintenance, and dispute status on neglect
- Paginated observer inspection for boundary markers
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE boundary_markers(
    id INTEGER PRIMARY KEY,
    first_site INTEGER NOT NULL REFERENCES settlements(id),
    second_site INTEGER NOT NULL REFERENCES settlements(id),
    placed_year INTEGER NOT NULL,
    condition INTEGER NOT NULL DEFAULT 90 CHECK(condition BETWEEN 0 AND 100),
    disputed INTEGER NOT NULL DEFAULT 0 CHECK(disputed IN (0,1)),
    last_checked INTEGER NOT NULL,
    UNIQUE(first_site,second_site),
    CHECK(first_site<second_site)
);
"""


def step_markers(db, year, seed):
    """Place boundary markers along neighboring settlement pairs and inspect wear."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 10').fetchall()
    ids = [s[0] for s in sites]
    for i in range(len(ids) - 1):
        a, b = ids[i], ids[i + 1]
        if a >= b:
            continue
        if db.execute(
            'SELECT 1 FROM boundary_markers WHERE first_site=? AND second_site=?', (a, b)
        ).fetchone():
            continue
        rng = rng_for(seed, 'bmarker-new', a, b, year)
        if rng.randrange(100) < 30:
            db.execute(
                '''INSERT OR IGNORE INTO boundary_markers(first_site,second_site,placed_year,condition,disputed,last_checked)
                   VALUES(?,?,?,90,0,?)''',
                (a, b, year, year),
            )

    rows = db.execute(
        'SELECT id,first_site,second_site,condition FROM boundary_markers ORDER BY id'
    ).fetchall()
    for mid, a, _b, cond in rows:
        rng = rng_for(seed, 'bmarker-step', mid, year)
        new_cond = max(0, cond - (2 + rng.randrange(3)))
        if new_cond < 45 and db.execute(
            'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=18',
            (a,),
        ).rowcount:
            new_cond = min(100, new_cond + 25)
        disputed = int(new_cond < 30)
        db.execute(
            'UPDATE boundary_markers SET condition=?,disputed=?,last_checked=? WHERE id=?',
            (new_cond, disputed, year, mid),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'boundary-markers-enabled'):
        return
    step_markers(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for mid, a, b, yr, cond, disp, lyr in page_rows(
        db,
        '''SELECT id,first_site,second_site,placed_year,condition,disputed,last_checked
           FROM boundary_markers ORDER BY disputed DESC,id DESC''',
        (),
        page,
    ):
        flag = 'DISPUTED' if disp else 'clear'
        print(f'#{mid} #{a}-#{b} [{flag}] | cond {cond}% | placed {yr}, checked {lyr}')
