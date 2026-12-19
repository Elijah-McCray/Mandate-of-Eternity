"""Use dated shortages from viable commissions to rank upstream work."""

from mandate_sim.runtime.registry import page_rows


SCHEMA = """
CREATE TABLE commission_shortages(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    design INTEGER NOT NULL REFERENCES process_designs(id), year INTEGER NOT NULL,
    material TEXT NOT NULL, needed INTEGER NOT NULL CHECK(needed>0),
    free INTEGER NOT NULL CHECK(free>=0 AND free<needed),
    due_year INTEGER NOT NULL CHECK(due_year>=year),
    PRIMARY KEY(settlement,design,year,material)
);
CREATE INDEX commission_shortage_history ON commission_shortages(settlement,year DESC,material);
"""

MARKET_SCHEMA = """
CREATE TABLE commission_market_pressure(
    settlement INTEGER NOT NULL REFERENCES settlements(id), product TEXT NOT NULL,
    year INTEGER NOT NULL, deficit INTEGER NOT NULL CHECK(deficit>0),
    applied INTEGER NOT NULL CHECK(applied BETWEEN 1 AND deficit),
    PRIMARY KEY(settlement,product,year)
);
"""


def record(db, site, design, year, due_year, shortages):
    """
     * Record.
     *
     * Parameters: db, site, design, year, due_year, shortages.
    """
    db.executemany("""INSERT INTO commission_shortages VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(settlement,design,year,material) DO UPDATE
        SET needed=excluded.needed,free=excluded.free,due_year=excluded.due_year""",
        ((site,design,year,material,needed,free,due_year) for material,needed,free in shortages))


def priorities(db, site, year):
    # Several versioned designs may express the same need. Count the largest
    # deficit per downstream product before combining independent demands.
    """
     * Priorities.
     *
     * Parameters: db, site, year.
    """
    return dict(db.execute("""SELECT material,sum(deficit) FROM (
        SELECT q.material,d.process,max(q.needed-q.free) AS deficit
        FROM commission_shortages q JOIN process_designs d ON d.id=q.design
        WHERE q.settlement=? AND q.year=? GROUP BY q.material,d.process
    ) GROUP BY material""",(site,year-1)))


def inspect(db, site, page=1):
    """
     * Inspect.
     *
     * Parameters: db, site, page.
    """
    for year,process,revision,material,needed,free,due in page_rows(db,"""
        SELECT q.year,d.process,d.revision,q.material,q.needed,q.free,q.due_year
        FROM commission_shortages q JOIN process_designs d ON d.id=q.design
        WHERE q.settlement=? ORDER BY q.year DESC,q.design DESC,q.material
    """,(site,),page):
        print(f'{year} | {process} v{revision} | {material}: {free}/{needed} usable through year {due}')


def market_history(db, site, page=1):
    """
     * Market history.
     *
     * Parameters: db, site, page.
    """
    for year,product,deficit,applied,stock,desired,price in page_rows(db,"""
        SELECT p.year,p.product,p.deficit,p.applied,g.available,g.desired,g.price
        FROM commission_market_pressure p JOIN goods_prices g USING(settlement,product,year)
        WHERE p.settlement=? ORDER BY p.year DESC,p.product
    """,(site,),page):
        print(f'{year} | {product} | commission deficit {deficit}, demand added {applied} | '
              f'{stock}/{desired} on hand | {price} coins')
