"""Paper mill and spirit-rag sheet production supporting scriptoria and archives.

Implements Sections 021, 058, and 102 of the Mandate of Eternity specification:
- Logs `paper_batches` recording sheets milled, wood/fiber demand, and quality
  grade (`imperial_rag`, `scriptorium`, `ordinary`).
- Degrades grade when local `timber_grove_logs` show `overcut` shortages.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE paper_batches(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    miller INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    sheets_made INTEGER NOT NULL CHECK(sheets_made>=1),
    grade TEXT NOT NULL CHECK(grade IN ('imperial_rag','scriptorium','ordinary'))
);
CREATE INDEX pb_by_site_yr ON paper_batches(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class PaperBatchEntry:
    """Compact summary of an annual paper mill batch."""
    sheets_made: int
    grade: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_paper(db, year, seed):
    # Record actual papermill orders (the workshop system already pays labor,
    # consumes wood/fiber and adds sheets to craft stock).
    rows = db.execute("""SELECT o.shop,o.year,s.settlement,o.operator,o.units,p.comprehension,
        EXISTS(SELECT 1 FROM timber_grove_logs t WHERE t.settlement=s.settlement
            AND t.canopy_status='overcut' AND t.year BETWEEN o.year-1 AND o.year)
        FROM workshop_orders o JOIN artisan_shops s ON s.id=o.shop
        JOIN people p ON p.id=o.operator WHERE o.year=? AND o.product='paper'
        AND NOT EXISTS(SELECT 1 FROM paper_batch_sources x WHERE x.shop=o.shop AND x.year=o.year)
        ORDER BY o.shop""", (year,)).fetchall()
    for shop, yr, site, pid, sheets, comp, overcut in rows:
        rng = rng_for(seed, 'paper-grade', shop, yr)
        score = comp // 2 + rng.randrange(45) - 16 * overcut
        grade = 'imperial_rag' if score >= 74 else 'scriptorium' if score >= 44 else 'ordinary'
        bid = db.execute("""INSERT INTO paper_batches(settlement,miller,year,sheets_made,grade)
            VALUES(?,?,?,?,?)""", (site,pid,yr,sheets,grade)).lastrowid
        db.execute('INSERT INTO paper_batch_sources VALUES(?,?,?)', (bid,shop,yr))


def step(world, year):
    if not rules.get(world.db, 'paper-batches-enabled'):
        return
    _step_paper(world.db, year, world.seed)


def inspect(db, page=1):
    """Display paper mill batches and sheet grades."""
    for bid, site_id, pid, yr, sheets, grade in page_rows(
        db,
        '''SELECT id,settlement,miller,year,sheets_made,grade
           FROM paper_batches ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Paper #{bid} | site #{site_id} miller #{pid} yr {yr} | '
            f'{sheets} sheets ({grade})'
        )
