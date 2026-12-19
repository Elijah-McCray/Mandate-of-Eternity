"""Craft apprenticeship indentures, mastery progression, and graduation records.

Implements Sections 029, 055, and 074 of the Mandate of Eternity specification:
- Indentures binding young residents to master artisans in local trades
- Annual skill progression, completion milestones, and dropout handling
- Guild reputation boosts when apprentices graduate as journeymen
- Paginated observer inspection for apprenticeship indentures
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE artisan_apprenticeships(
    id INTEGER PRIMARY KEY,
    apprentice INTEGER NOT NULL REFERENCES people(id),
    master INTEGER REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    trade TEXT NOT NULL CHECK(trade IN ('smithing','carpentry','pottery','weaving','masonry','apothecary')),
    started_year INTEGER NOT NULL,
    skill INTEGER NOT NULL DEFAULT 12 CHECK(skill BETWEEN 0 AND 100),
    years_served INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','graduated','released','ended'))
);
CREATE INDEX apprenticeships_by_site ON artisan_apprenticeships(settlement,status,id DESC);
"""

TRADES = ('smithing', 'carpentry', 'pottery', 'weaving', 'masonry', 'apothecary')


def step_apprenticeships(db, year, seed):
    """Enroll young residents in trade apprenticeships and advance training."""
    youths = db.execute(
        '''SELECT
            id,
            home
        FROM people
           WHERE death IS NULL AND (?-birth) BETWEEN 14 AND 26
             AND NOT EXISTS (
                 SELECT 1 FROM artisan_apprenticeships a
                 WHERE a.apprentice=people.id AND a.status='active'
             )
           ORDER BY birth DESC,id LIMIT 12''', (year,)
    ).fetchall()
    for pid, site in youths:
        rng = rng_for(seed, 'apprentice-new', pid, year)
        if rng.randrange(100) >= 24:
            continue
        master = db.execute(
            '''SELECT id FROM people
               WHERE home=? AND death IS NULL AND (?-birth)>=35 AND id<>?
               ORDER BY birth ASC,id LIMIT 1''',
            (site, year, pid),
        ).fetchone()
        trade = TRADES[rng.randrange(len(TRADES))]
        db.execute(
            '''INSERT INTO artisan_apprenticeships(apprentice,master,settlement,trade,started_year,skill,status)
               VALUES(?,?,?,?,?,12,'active')''',
            (pid, master[0] if master else None, site, trade, year),
        )

    rows = db.execute(
        '''SELECT
            a.id,
            a.apprentice,
            a.master,
            a.settlement,
            a.skill,
            a.years_served,
            p.death
        FROM artisan_apprenticeships a JOIN people p ON p.id=a.apprentice
           WHERE a.status='active' ORDER BY a.id'''
    ).fetchall()
    for aid, pid, mid, site, skill, years, death in rows:
        if death is not None:
            db.execute(
                "UPDATE artisan_apprenticeships SET status='ended' WHERE id=?",
                (aid,),
            )
            continue
        rng = rng_for(seed, 'apprentice-step', aid, year)
        mentor_bonus = 0
        if mid is not None:
            alive = db.execute(
                'SELECT 1 FROM people WHERE id=? AND death IS NULL', (mid,)
            ).fetchone()
            if alive:
                mentor_bonus = 5
            else:
                mid = None
        new_skill = min(100, skill + 10 + rng.randrange(9) + mentor_bonus)
        years += 1
        if new_skill >= 85 or years >= 7:
            status = 'graduated'
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+1 WHERE settlement=?',
                (site,),
            )
        elif rng.randrange(100) < 4:
            status = 'released'
        else:
            status = 'active'
        db.execute(
            '''UPDATE artisan_apprenticeships
               SET master=?,skill=?,years_served=?,status=?
               WHERE id=?''',
            (mid, new_skill, years, status, aid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'artisan-apprentices-enabled'):
        return
    step_apprenticeships(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for aid, pid, mid, site, trade, yr, skill, yrs, status in page_rows(
        db,
        '''SELECT id,apprentice,master,settlement,trade,started_year,skill,years_served,status
           FROM artisan_apprenticeships ORDER BY skill DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Indenture #{aid} app #{pid} master #{mid or "-"} site #{site} {trade} [{status}] '
            f'| skill {skill}% | {yrs} yrs | started {yr}'
        )
