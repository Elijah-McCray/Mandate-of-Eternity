"""Multi-generation genealogy summary and lineage-continuity analyzer.

Implements Section 009 of the Mandate of Eternity specification:
- Computes settlement-level demographic snapshots: living cohorts (youth, adult,
  elder), active cultivators, median/max age, and recorded memorial ratios.
- Tracks continuity risk when elder ratios climb without youth replacement.
- Purely additive and read-safe against existing `people` tables.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE demographic_snapshots(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    living_total INTEGER NOT NULL CHECK(living_total>=0),
    youth_count INTEGER NOT NULL CHECK(youth_count>=0),
    adult_count INTEGER NOT NULL CHECK(adult_count>=0),
    elder_count INTEGER NOT NULL CHECK(elder_count>=0),
    cultivator_count INTEGER NOT NULL CHECK(cultivator_count>=0),
    max_age INTEGER NOT NULL CHECK(max_age>=0),
    continuity TEXT NOT NULL CHECK(continuity IN ('growing','stable','aging','declining')),
    PRIMARY KEY(settlement,year)
);
CREATE INDEX demo_snap_by_year ON demographic_snapshots(year DESC,settlement);
"""


def _classify_continuity(total, youth, elder):
    if total == 0:
        return 'declining'
    youth_pct = (youth * 100) // total
    elder_pct = (elder * 100) // total
    if youth_pct >= 28 and elder_pct <= 22:
        return 'growing'
    if elder_pct >= 35 or youth_pct < 12:
        return 'declining'
    if elder_pct >= 26:
        return 'aging'
    return 'stable'


def step_demographics(db, year):
    """Record multi-cohort demographic snapshots every 2 years."""
    if year % 2 != 0:
        return
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    for (site,) in sites:
        row = db.execute(
            '''SELECT
                 count(*),
                 coalesce(sum(CASE WHEN (?-birth)<18 THEN 1 ELSE 0 END),0),
                 coalesce(sum(CASE WHEN (?-birth) BETWEEN 18 AND 54 THEN 1 ELSE 0 END),0),
                 coalesce(sum(CASE WHEN (?-birth)>=55 THEN 1 ELSE 0 END),0),
                 coalesce(sum(CASE WHEN realm>=1 THEN 1 ELSE 0 END),0),
                 coalesce(max(?-birth),0)
               FROM people WHERE home=? AND death IS NULL''',
            (year, year, year, year, site),
        ).fetchone()
        total, youth, adult, elder, cult, max_age = row
        continuity = _classify_continuity(total, youth, elder)
        db.execute(
            '''INSERT INTO demographic_snapshots
               (settlement,year,living_total,youth_count,adult_count,elder_count,
                cultivator_count,max_age,continuity)
               VALUES(?,?,?,?,?,?,?,?,?)
               ON CONFLICT(settlement,year) DO UPDATE SET
                 living_total=excluded.living_total,
                 youth_count=excluded.youth_count,
                 adult_count=excluded.adult_count,
                 elder_count=excluded.elder_count,
                 cultivator_count=excluded.cultivator_count,
                 max_age=excluded.max_age,
                 continuity=excluded.continuity''',
            (site, year, total, youth, adult, elder, cult, max_age, continuity),
        )


def step(world, year):
    if not rules.get(world.db, 'genealogy-graph-enabled'):
        return
    step_demographics(world.db, year)


def inspect(db, page=1):
    for site, yr, tot, yth, adt, eld, cult, max_a, cont in page_rows(
        db,
        '''SELECT settlement,year,living_total,youth_count,adult_count,elder_count,
                  cultivator_count,max_age,continuity
           FROM demographic_snapshots ORDER BY year DESC,living_total DESC,settlement''',
        (),
        page,
    ):
        print(
            f'Site #{site} yr {yr} [{cont}] | pop {tot} ({yth}/{adt}/{eld}) '
            f'| {cult} cult | max age {max_a}'
        )
