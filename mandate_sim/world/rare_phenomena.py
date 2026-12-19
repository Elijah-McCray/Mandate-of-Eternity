"""Rare multi-settlement spiritual phenomena and equilibrium records.

Implements Sections 070 and 089 of the Mandate of Eternity specification:
- Rare world-scale phenomena (qi tide, auroral veil, spirit rain, meteor arc, dry squall)
- Duration, intensity, settlement reach and ambient qi perturbation
- Local news notices so residents remember striking sky/field anomalies
- Paginated observer inspection for recorded phenomena and impacts
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE rare_phenomena(
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN (
        'qi_tide','auroral_veil','spirit_rain','meteor_arc','dry_squall'
    )),
    start_year INTEGER NOT NULL,
    end_year INTEGER NOT NULL,
    intensity INTEGER NOT NULL CHECK(intensity BETWEEN 10 AND 100),
    qi_delta INTEGER NOT NULL,
    affected_sites INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL
);
CREATE INDEX rare_phenomena_by_year ON rare_phenomena(start_year DESC,id DESC);
CREATE TABLE phenomenon_impacts(
    phenomenon INTEGER NOT NULL REFERENCES rare_phenomena(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    qi_before INTEGER NOT NULL,
    qi_after INTEGER NOT NULL,
    PRIMARY KEY(phenomenon,settlement,year)
);
"""


@dataclass(frozen=True)
class PhenomenonSpec:
    """
     * Phenomenon spec data and behavior.
    """
    kind: str
    qi_delta: int
    duration: int
    label: str


SPECS = (
    PhenomenonSpec('qi_tide', 4, 2, 'a rising ambient qi tide swept the valleys'),
    PhenomenonSpec('auroral_veil', 2, 1, 'pale jade curtains drifted across the night sky'),
    PhenomenonSpec('spirit_rain', 3, 1, 'warm silver rain nourished fields and spirit herbs'),
    PhenomenonSpec('meteor_arc', 1, 1, 'bright ember arcs crossed the zenith before dawn'),
    PhenomenonSpec('dry_squall', -3, 2, 'harsh dust squalls unsettled local qi veins'),
)


def _table_exists(db, name):
    """
     * Table exists.
     *
     * Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def step_phenomena(db, year, seed):
    """Occasionally trigger a rare multi-settlement phenomenon and apply bounded qi effects."""
    rng = rng_for(seed, 'rare-phenomenon', year)
    if rng.randrange(100) < 12:
        spec = SPECS[rng.randrange(len(SPECS))]
        intensity = 30 + rng.randrange(65)
        sites = db.execute('SELECT id,qi FROM settlements ORDER BY id LIMIT 10').fetchall()
        pid = db.execute(
            '''INSERT INTO rare_phenomena
            (kind,start_year,end_year,intensity,qi_delta,affected_sites,note)
            VALUES(?,?,?,?,?,?,?)''',
            (spec.kind, year, year + spec.duration - 1, intensity, spec.qi_delta, len(sites), spec.label),
        ).lastrowid
        detail = f'Rare phenomenon {spec.kind} (#{pid}, intensity {intensity}): {spec.label}'
        ev = record(db, year, 'rare_phenomenon', None, detail)
        for sid, qi in sites:
            new_qi = max(0, min(100, qi + spec.qi_delta))
            db.execute('UPDATE settlements SET qi=? WHERE id=?', (new_qi, sid))
            db.execute(
                '''INSERT OR IGNORE INTO phenomenon_impacts(phenomenon,settlement,year,qi_before,qi_after)
                   VALUES(?,?,?,?,?)''',
                (pid, sid, year, qi, new_qi),
            )
        if sites and _table_exists(db, 'news_notices'):
            from mandate_sim.society import news
            news.add_notice(db, year, sites[0][0], 'discovery', detail, event=ev, lifetime=6)


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'rare-phenomena-enabled'):
        return
    step_phenomena(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for pid, kind, syr, eyr, inten, qd, cnt, note in page_rows(
        db,
        '''SELECT id,kind,start_year,end_year,intensity,qi_delta,affected_sites,note
           FROM rare_phenomena ORDER BY start_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'#{pid} {kind} ({syr}-{eyr}) | intensity {inten} | qi {qd:+d} '
            f'| {cnt} towns | {note}'
        )
