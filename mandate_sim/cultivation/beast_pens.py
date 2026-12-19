"""Tamed spirit-beast pens, fodder reserves, and breeding logs.

Implements Sections 049, 055, and 094 of the Mandate of Eternity specification:
- Sect and town spirit-beast pens housing mounts, couriers, and ward beasts
- Species tracking, fodder reserves, temperament control, and births
- Synergy with local herb gardens for healthier beast stock
- Paginated observer inspection for spirit-beast pens
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE beast_pens(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    organization INTEGER REFERENCES organizations(id),
    built_year INTEGER NOT NULL,
    species TEXT NOT NULL CHECK(species IN ('jade_crane','cloud_deer','iron_hound','river_carp','mist_fox')),
    headcount INTEGER NOT NULL DEFAULT 3 CHECK(headcount>=0),
    fodder INTEGER NOT NULL DEFAULT 60 CHECK(fodder BETWEEN 0 AND 100),
    temperament INTEGER NOT NULL DEFAULT 68 CHECK(temperament BETWEEN 0 AND 100),
    foals_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('thriving','steady','strained','empty'))
);
CREATE INDEX beast_pens_by_site ON beast_pens(settlement,status,id DESC);
"""

SPECIES = ('jade_crane', 'cloud_deer', 'iron_hound', 'river_carp', 'mist_fox')


def step_pens(db, year, seed):
    """Build spirit-beast pens and manage annual fodder, temperament, and births."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=75 AND e.treasury>=24
             AND (SELECT count(*) FROM beast_pens b
                  WHERE b.settlement=s.id AND b.status<>'empty')<2
           ORDER BY s.qi DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'beast-pen-new', site, year)
        if rng.randrange(100) >= 18:
            continue
        org = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site,),
        ).fetchone()
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-10 WHERE settlement=? AND treasury>=24',
            (site,),
        ).rowcount:
            sp = SPECIES[rng.randrange(len(SPECIES))]
            db.execute(
                '''INSERT INTO beast_pens
                   (settlement,organization,built_year,species,headcount,fodder,temperament,status)
                   VALUES(?,?,?,?,3,65,68,'steady')''',
                (site, org[0] if org else None, year, sp),
            )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            headcount,
            fodder,
            temperament,
            foals_total
        FROM beast_pens WHERE status<>'empty' ORDER BY id'''
    ).fetchall()
    for pid, site, count, fodder, temp, foals in rows:
        rng = rng_for(seed, 'beast-pen-step', pid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        new_fodder = max(0, min(100, fodder + (6 if paid else -8)))
        new_temp = max(0, min(100, temp + (3 if new_fodder >= 45 else -5)))
        if count > 0 and new_fodder >= 55 and new_temp >= 55 and rng.randrange(100) < 28:
            count = min(24, count + 1)
            foals += 1
        elif new_fodder < 15 and count > 0 and rng.randrange(100) < 35:
            count -= 1

        if count == 0:
            status = 'empty'
        elif new_fodder < 30 or new_temp < 35:
            status = 'strained'
        elif count >= 6 and new_fodder >= 70:
            status = 'thriving'
        else:
            status = 'steady'
        db.execute(
            '''UPDATE beast_pens
               SET headcount=?,fodder=?,temperament=?,foals_total=?,status=?
               WHERE id=?''',
            (count, new_fodder, new_temp, foals, status, pid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'beast-pens-enabled'):
        return
    step_pens(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for pid, site, oid, yr, sp, count, fodder, temp, foals, status in page_rows(
        db,
        '''SELECT id,settlement,organization,built_year,species,headcount,
                  fodder,temperament,foals_total,status
           FROM beast_pens ORDER BY headcount DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Pen #{pid} site #{site} org #{oid or "-"} {sp} [{status}] '
            f'| {count} beasts ({foals} born) | fodder {fodder}% temp {temp}% | yr {yr}'
        )
