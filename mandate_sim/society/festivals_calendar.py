"""Annual civic festival calendar, attendance and cultural continuity.

Implements Sections 028, 078 and 108 of the Mandate of Eternity specification:
- Recurring seasonal festivals (spring planting, lantern night, harvest feast, winter hearth)
- Attendance, food/coin outlays, and local celebration quality
- Subtle morale/reputation continuity for participating settlements
- Paginated observer inspection for festival history
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE festival_calendar(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    season TEXT NOT NULL CHECK(season IN (
        'spring_planting','lantern_night','harvest_feast','winter_hearth'
    )),
    attendance INTEGER NOT NULL CHECK(attendance>=0),
    food_spent INTEGER NOT NULL DEFAULT 0 CHECK(food_spent>=0),
    coin_spent INTEGER NOT NULL DEFAULT 0 CHECK(coin_spent>=0),
    quality INTEGER NOT NULL CHECK(quality BETWEEN 10 AND 100),
    UNIQUE(settlement,year,season)
);
CREATE INDEX festival_cal_by_site ON festival_calendar(settlement,year DESC,id DESC);
"""

SEASONS = ('spring_planting', 'lantern_night', 'harvest_feast', 'winter_hearth')


def hold_festivals(db, year, seed):
    """Run one seasonal civic festival per prosperous settlement each year."""
    season = SEASONS[year % len(SEASONS)]
    sites = db.execute(
        '''SELECT
            s.id,
            s.population,
            s.food,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=50 AND s.shortage=0 AND s.food>=20 AND e.treasury>=10
           ORDER BY s.id LIMIT 12'''
    ).fetchall()
    for site, pop, _food, _treas in sites:
        rng = rng_for(seed, 'fest-cal', site, year)
        food_cost = max(2, pop // 60)
        coin_cost = max(1, pop // 80)
        if not db.execute(
            'UPDATE settlements SET food=food-? WHERE id=? AND food>=?',
            (food_cost, site, food_cost + 10),
        ).rowcount:
            continue
        if not db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (coin_cost, site, coin_cost + 5),
        ).rowcount:
            db.execute('UPDATE settlements SET food=food+? WHERE id=?', (food_cost, site))
            continue
        attendance = max(10, (pop * (55 + rng.randrange(30))) // 100)
        quality = max(20, min(100, 45 + rng.randrange(45)))
        db.execute(
            '''INSERT OR IGNORE INTO festival_calendar
               (settlement,year,season,attendance,food_spent,coin_spent,quality)
               VALUES(?,?,?,?,?,?,?)''',
            (site, year, season, attendance, food_cost, coin_cost, quality),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'festival-calendar-enabled'):
        return
    hold_festivals(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,settlement,year,season,attendance,food_spent,coin_spent,quality
                 FROM festival_calendar WHERE settlement=? ORDER BY year DESC,id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,settlement,year,season,attendance,food_spent,coin_spent,quality
                 FROM festival_calendar ORDER BY year DESC,id DESC'''
        args = ()
    for fid, s_id, yr, season, att, fc, cc, qual in page_rows(db, sql, args, page):
        print(
            f'#{fid} site #{s_id} yr {yr} [{season}] | att {att} '
            f'| food {fc} coin {cc} | Q{qual}'
        )
