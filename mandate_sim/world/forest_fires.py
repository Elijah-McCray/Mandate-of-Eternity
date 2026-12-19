"""Seasonal forest-fire incidents, containment response, and timber-reserve impact.

Implements Sections 017, 058, and 097 of the Mandate of Eternity specification:
- Wildfire logs linked to settlements with drought/night-watch synergies
- Containment outcomes reducing treasury loss when night watches are active
- Timber-yard reserve damage when severe fires strike managed groves
- Paginated observer inspection for forest-fire records
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE forest_fire_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    intensity INTEGER NOT NULL CHECK(intensity BETWEEN 1 AND 5),
    acres_burned INTEGER NOT NULL CHECK(acres_burned>0),
    contained INTEGER NOT NULL DEFAULT 0 CHECK(contained IN (0,1)),
    outcome TEXT NOT NULL CHECK(outcome IN ('suppressed','contained','scorched'))
);
CREATE INDEX forest_fires_by_site ON forest_fire_logs(settlement,year DESC,id DESC);
"""


def _has_table(db, name):
    """
     * Has table.
     *
     * Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _has_alert_watch(db, settlement):
    """
     * Has alert watch.
     *
     * Parameters: db, settlement.
    """
    if not _has_table(db, 'night_watches'):
        return False
    return bool(
        db.execute(
            "SELECT 1 FROM night_watches WHERE settlement=? AND status='alert' LIMIT 1",
            (settlement,),
        ).fetchone()
    )


def step_fires(db, year, seed):
    """Evaluate rare annual forest fires and record suppression outcomes."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 24').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'forest-fire', site, year)
        if rng.randrange(100) >= 8:
            continue
        intensity = 1 + rng.randrange(5)
        acres = 12 * intensity + rng.randrange(25)
        watch = _has_alert_watch(db, site)
        if watch and intensity <= 3:
            outcome = 'suppressed'
            contained = 1
        elif intensity <= 3:
            outcome = 'contained'
            contained = 1
            db.execute(
                'UPDATE settlement_economy SET treasury=max(0,treasury-1) WHERE settlement=?',
                (site,),
            )
        else:
            outcome = 'scorched'
            contained = int(watch)
            loss = 2 if watch else 4
            db.execute(
                'UPDATE settlement_economy SET treasury=max(0,treasury-?) WHERE settlement=?',
                (loss, site),
            )
            if _has_table(db, 'timber_yards'):
                db.execute(
                    'UPDATE timber_yards SET grove_reserve=max(0,grove_reserve-?) WHERE settlement=?',
                    (6 * intensity, site),
                )
        db.execute(
            '''INSERT INTO forest_fire_logs(settlement,year,intensity,acres_burned,contained,outcome)
               VALUES(?,?,?,?,?,?)''',
            (site, year, intensity, acres, contained, outcome),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'forest-fires-enabled'):
        return
    step_fires(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for fid, site, yr, inten, acres, cont, outcome in page_rows(
        db,
        '''SELECT id,settlement,year,intensity,acres_burned,contained,outcome
           FROM forest_fire_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        flag = 'contained' if cont else 'uncontained'
        print(
            f'Fire #{fid} site #{site} yr {yr} [{outcome}] | int {inten}/5 '
            f'| {acres} acres | {flag}'
        )
