"""Annual almanac edition printings combining weather, river, and omen records.

Implements Sections 007, 052, and 078 of the Mandate of Eternity specification:
- Logs `almanac_editions` tracking copies printed and edition quality status
  (`accurate`, `dated`, `revised`).
- Draws live signals from `paper_batches` output and `divination_logs` hit
  outcomes when present.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE almanac_editions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    editor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    copies_printed INTEGER NOT NULL CHECK(copies_printed>=1),
    status TEXT NOT NULL CHECK(status IN ('accurate','dated','revised'))
);
CREATE INDEX ae_by_site_yr ON almanac_editions(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class AlmanacSummary:
    """Compact summary of an annual printed almanac edition."""
    copies_printed: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_almanacs(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_paper = _has_table(db, 'paper_batches')
    has_div = _has_table(db, 'divination_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'almanac-edit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        ed = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('scribe')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not ed:
            continue
        pid, comp = ed
        good_paper = bool(
            has_paper
            and db.execute(
                "SELECT 1 FROM paper_batches WHERE settlement=? AND grade IN ('imperial_rag','scriptorium') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        has_hit = bool(
            has_div
            and db.execute(
                "SELECT 1 FROM divination_logs WHERE settlement=? AND outcome='hit' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        copies = (20 + rng.randrange(40)) + (25 if good_paper else 0)
        score = (comp // 2) + (16 if has_hit else 0) + rng.randrange(40)
        if score >= 68:
            status = 'accurate'
        elif score >= 42:
            status = 'revised'
        else:
            status = 'dated'
        db.execute(
            '''INSERT INTO almanac_editions(settlement,editor,year,copies_printed,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, copies, status),
        )


def step(world, year):
    if not rules.get(world.db, 'almanac-editions-enabled'):
        return
    _step_almanacs(world.db, year, world.seed)


def inspect(db, page=1):
    """Display annual almanac editions and accuracy statuses."""
    for aid, site_id, pid, yr, copies, status in page_rows(
        db,
        '''SELECT id,settlement,editor,year,copies_printed,status
           FROM almanac_editions ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Almanac #{aid} | site #{site_id} editor #{pid} yr {yr} | '
            f'{copies} copies ({status})'
        )
