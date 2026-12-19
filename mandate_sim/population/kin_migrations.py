"""Household and kin-group migration ledgers between settlements.

Implements Sections 036, 056, and 070 of the Mandate of Eternity specification:
- Multi-person kin moves triggered by opportunity, drought, or flood stress
- Origin/destination tracking, reason classification, and integration status
- Paginated observer inspection for kin migration records
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE kin_migrations(
    id INTEGER PRIMARY KEY,
    from_site INTEGER NOT NULL REFERENCES settlements(id),
    to_site INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    households INTEGER NOT NULL CHECK(households>0),
    reason TEXT NOT NULL CHECK(reason IN ('trade','drought','flood','kinship','craft_work')),
    status TEXT NOT NULL CHECK(status IN ('traveling','settled','returned')),
    CHECK(from_site<>to_site)
);
CREATE INDEX kin_migrations_by_year ON kin_migrations(year DESC,id DESC);
"""

REASONS = ('trade', 'drought', 'flood', 'kinship', 'craft_work')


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


def _stress_reason(db, site, year):
    """
     * Stress reason.
     *
     * Parameters: db, site, year.
    """
    if _has_table(db, 'drought_logs') and db.execute(
        "SELECT 1 FROM drought_logs WHERE settlement=? AND year=? AND outcome='parched' LIMIT 1",
        (site, year),
    ).fetchone():
        return 'drought'
    if _has_table(db, 'river_flood_events') and db.execute(
        "SELECT 1 FROM river_flood_events WHERE settlement=? AND year=? AND outcome='breached' LIMIT 1",
        (site, year),
    ).fetchone():
        return 'flood'
    return None


def step_migrations(db, year, seed):
    """Record new kin migrations and settle previously traveling groups."""
    db.execute("UPDATE kin_migrations SET status='settled' WHERE status='traveling' AND year<?", (year,))
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()]
    if len(sites) < 2:
        return
    for origin in sites:
        rng = rng_for(seed, 'kin-mig', origin, year)
        stress = _stress_reason(db, origin, year)
        chance = 45 if stress else 10
        if rng.randrange(100) >= chance:
            continue
        dest = sites[rng.randrange(len(sites))]
        if dest == origin:
            continue
        reason = stress or REASONS[rng.randrange(len(REASONS))]
        households = 1 + rng.randrange(4 if stress else 2)
        db.execute(
            '''INSERT INTO kin_migrations(from_site,to_site,year,households,reason,status)
               VALUES(?,?,?,?,?,'traveling')''',
            (origin, dest, year, households, reason),
        )


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'kin-migrations-enabled'):
        return
    step_migrations(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """
     * Inspect.
     *
     * Parameters: db, page.
    """
    for mid, src, dst, yr, hh, reason, status in page_rows(
        db,
        '''SELECT id,from_site,to_site,year,households,reason,status
           FROM kin_migrations ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Migration #{mid} #{src}->#{dst} yr {yr} [{status}] '
            f'| {hh} hh | reason: {reason}'
        )
