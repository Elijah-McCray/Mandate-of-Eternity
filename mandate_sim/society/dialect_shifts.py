"""Regional dialect drift, mutual intelligibility and trade-route convergence.

Implements Sections 028, 078 and 102 of the Mandate of Eternity specification:
- Named local dialects anchored to settlements with divergence scores
- Gradual generational vocabulary drift when isolated
- Convergence along high-trust trade corridors
- Paginated observer inspection for dialect profiles
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE settlement_dialects(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    dialect_name TEXT NOT NULL,
    origin_family TEXT NOT NULL,
    divergence INTEGER NOT NULL DEFAULT 0 CHECK(divergence BETWEEN 0 AND 100),
    loanwords INTEGER NOT NULL DEFAULT 0 CHECK(loanwords>=0),
    last_year INTEGER NOT NULL
);
"""

FAMILIES = ('River Tongue', 'Highland Speech', 'Valley Cant', 'Marsh Register')


def step_dialects(db, year, seed):
    """Initialize settlement dialects and apply slow drift or trade convergence."""
    sites = db.execute('SELECT id,name,terrain FROM settlements ORDER BY id').fetchall()
    for site, sname, terrain in sites:
        if not db.execute(
            'SELECT 1 FROM settlement_dialects WHERE settlement=?', (site,)
        ).fetchone():
            fam = (
                'Highland Speech' if terrain == 'highland'
                else 'Marsh Register' if terrain == 'wetland'
                else 'River Tongue' if terrain == 'river valley'
                else 'Valley Cant'
            )
            dname = f'{sname.split(" (")[0]} {fam.split()[1]}'
            db.execute(
                '''INSERT INTO settlement_dialects(settlement,dialect_name,origin_family,divergence,loanwords,last_year)
                   VALUES(?,?,?,5,0,?)''',
                (site, dname, fam, year),
            )

    has_rel = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='regional_relations'"
    ).fetchone() is not None
    rows = db.execute(
        'SELECT settlement,divergence,loanwords FROM settlement_dialects ORDER BY settlement'
    ).fetchall()
    for site, div, loans in rows:
        rng = rng_for(seed, 'dialect-drift', site, year)
        if rng.randrange(100) >= 30:
            continue
        partners = 0
        if has_rel:
            partners = db.execute(
                '''SELECT count(*) FROM regional_relations
                   WHERE (first=? OR second=?) AND trust>=55''',
                (site, site),
            ).fetchone()[0]
        if partners >= 2:
            new_div = max(0, div - 1)
            new_loans = loans + 1
        else:
            new_div = min(100, div + 1)
            new_loans = loans
        db.execute(
            'UPDATE settlement_dialects SET divergence=?,loanwords=?,last_year=? WHERE settlement=?',
            (new_div, new_loans, year, site),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'dialects-enabled'):
        return
    step_dialects(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for site, dname, fam, div, loans, yr in page_rows(
        db,
        '''SELECT settlement,dialect_name,origin_family,divergence,loanwords,last_year
           FROM settlement_dialects ORDER BY divergence DESC,settlement''',
        (),
        page,
    ):
        print(
            f'site #{site} {dname} ({fam}) | divergence {div}% '
            f'| loanwords {loans} | yr {yr}'
        )
