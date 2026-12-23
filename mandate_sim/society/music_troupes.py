"""Musical troupe performances, repertoire traditions, and patronage ledgers.

Implements Sections 028, 053, and 105 of the Mandate of Eternity specification:
- Logs `music_performances` (`court_qinzheng`, `temple_bell`, `river_ballad`,
  `martial_drum`) led by local musicians across settlements.
- Connects patronage and turnout to live `cultural_festivals` when present,
  recording performance quality (`masterwork`, `accomplished`, `modest`) and
  coin patronage earned.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE music_performances(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    performer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    style TEXT NOT NULL CHECK(style IN ('court_qinzheng','temple_bell','river_ballad','martial_drum')),
    festival_linked INTEGER NOT NULL CHECK(festival_linked IN (0,1)),
    attendance INTEGER NOT NULL CHECK(attendance>=1),
    patronage INTEGER NOT NULL CHECK(patronage>=0),
    quality_grade TEXT NOT NULL CHECK(quality_grade IN ('masterwork','accomplished','modest'))
);
CREATE INDEX mp_by_site_yr ON music_performances(settlement,year DESC,id DESC);
"""

STYLES = ('court_qinzheng', 'temple_bell', 'river_ballad', 'martial_drum')


@dataclass(frozen=True)
class PerformanceRecord:
    """Compact summary of a musical troupe performance."""
    style: str
    quality_grade: str
    attendance: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_music(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_fest = _has_table(db, 'cultural_festivals')
    for (site_id,) in sites:
        rng = rng_for(seed, 'music-troupe', site_id, year)
        if rng.randrange(100) >= 26:
            continue
        artist = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not artist:
            continue
        pid, comp = artist
        linked = 0
        if has_fest and db.execute(
            "SELECT 1 FROM cultural_festivals WHERE settlement=? AND status='held' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
        ).fetchone():
            linked = 1
        style = STYLES[rng.randrange(len(STYLES))]
        attendance = 18 + rng.randrange(60) + (35 if linked else 0)
        score = (comp // 2) + (12 if linked else 0) + rng.randrange(42)
        if score >= 78:
            grade = 'masterwork'
            patronage = 16 + rng.randrange(28)
        elif score >= 46:
            grade = 'accomplished'
            patronage = 6 + rng.randrange(14)
        else:
            grade = 'modest'
            patronage = 1 + rng.randrange(6)
        db.execute(
            '''INSERT INTO music_performances(settlement,performer,year,style,festival_linked,attendance,patronage,quality_grade)
               VALUES(?,?,?,?,?,?,?,?)''',
            (site_id, pid, year, style, linked, attendance, patronage, grade),
        )


def step(world, year):
    if not rules.get(world.db, 'music-troupes-enabled'):
        return
    _step_music(world.db, year, world.seed)


def inspect(db, page=1):
    """Display musical troupe performances, styles, and patronage."""
    for mid, site_id, pid, yr, style, linked, att, pat, grade in page_rows(
        db,
        '''SELECT id,settlement,performer,year,style,festival_linked,attendance,patronage,quality_grade
           FROM music_performances ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        tag = 'festival' if linked else 'standing'
        print(
            f'Performance #{mid} | site #{site_id} artist #{pid} yr {yr} | '
            f'{style} ({grade}, {tag}, att {att}, coin {pat})'
        )
