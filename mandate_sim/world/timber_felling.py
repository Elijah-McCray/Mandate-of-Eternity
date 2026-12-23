"""Timber grove felling, replanting quotas, and canopy depletion tracking.

Implements Sections 020, 023, and 090 of the Mandate of Eternity specification:
- Logs `timber_grove_logs` recording harvested timber units, replanted saplings,
  and grove canopy status (`sustainable`, `thinned`, `overcut`).
- Degrades canopy condition when local `ecological_pollution_sites` are critical
  or felling exceeds replanting.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE timber_grove_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    forester INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    timber_cut INTEGER NOT NULL CHECK(timber_cut>=0),
    saplings_planted INTEGER NOT NULL CHECK(saplings_planted>=0),
    canopy_status TEXT NOT NULL CHECK(canopy_status IN ('sustainable','thinned','overcut'))
);
CREATE INDEX tgl_by_site_yr ON timber_grove_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TimberEntry:
    """Compact summary of an annual timber grove felling log."""
    timber_cut: int
    saplings_planted: int
    canopy_status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_timber(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_poll = _has_table(db, 'ecological_pollution_sites')
    for (site_id,) in sites:
        rng = rng_for(seed, 'timber-grove', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        forester = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('farmer')) ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not forester:
            continue
        pid = forester[0]
        polluted = bool(
            has_poll
            and db.execute(
                "SELECT 1 FROM ecological_pollution_sites WHERE settlement=? AND status='critical' LIMIT 1",
                (site_id,),
            ).fetchone()
        )
        cut = 6 + rng.randrange(18)
        planted = rng.randrange(16)
        if polluted or cut > planted + 10:
            status = 'overcut'
        elif cut > planted + 3:
            status = 'thinned'
        else:
            status = 'sustainable'
        db.execute(
            '''INSERT INTO timber_grove_logs(settlement,forester,year,timber_cut,saplings_planted,canopy_status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, cut, planted, status),
        )


def step(world, year):
    if not rules.get(world.db, 'timber-felling-enabled'):
        return
    _step_timber(world.db, year, world.seed)


def inspect(db, page=1):
    """Display timber grove felling logs, replanting, and canopy status."""
    for tid, site_id, pid, yr, cut, planted, status in page_rows(
        db,
        '''SELECT id,settlement,forester,year,timber_cut,saplings_planted,canopy_status
           FROM timber_grove_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Timber #{tid} | site #{site_id} forester #{pid} yr {yr} | '
            f'cut={cut} planted={planted} ({status})'
        )
