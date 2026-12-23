"""Dao comprehension pavilions housing inscriptions, lectures, and stone steles.

Implements Sections 047, 073, and 092 of the Mandate of Eternity specification:
- Open-air and courtyard Dao pavilions erected by sects or prosperous towns
- Carved stone steles preserving doctrines with measurable clarity and wear
- Annual contemplation gatherings granting insight progress to attending disciples
- Condition upkeep, weathering decay, and paginated observer inspection
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE dao_pavilions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    organization INTEGER REFERENCES organizations(id),
    built_year INTEGER NOT NULL,
    theme TEXT NOT NULL CHECK(theme IN ('stillness','cycle','mountain','river','starlight','void')),
    stele_clarity INTEGER NOT NULL DEFAULT 76 CHECK(stele_clarity BETWEEN 0 AND 100),
    condition INTEGER NOT NULL DEFAULT 90 CHECK(condition BETWEEN 0 AND 100),
    gatherings_total INTEGER NOT NULL DEFAULT 0,
    visitors_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('open','weathered','ruined'))
);
CREATE TABLE dao_pavilion_steles(
    id INTEGER PRIMARY KEY,
    pavilion INTEGER NOT NULL REFERENCES dao_pavilions(id),
    engraved_year INTEGER NOT NULL,
    author INTEGER REFERENCES people(id),
    topic TEXT NOT NULL CHECK(topic IN ('breath','foundation','patience','harmony','detachment')),
    clarity INTEGER NOT NULL DEFAULT 80 CHECK(clarity BETWEEN 0 AND 100)
);
CREATE INDEX dao_pavilions_by_site ON dao_pavilions(settlement,status,id DESC);
CREATE INDEX dao_steles_by_pavilion ON dao_pavilion_steles(pavilion,engraved_year DESC);
"""

THEMES = ('stillness', 'cycle', 'mountain', 'river', 'starlight', 'void')
TOPICS = ('breath', 'foundation', 'patience', 'harmony', 'detachment')


def step_pavilions(db, year, seed):
    """Build Dao pavilions, engrave new steles, and host annual gatherings."""
    sites = db.execute(
        '''SELECT
            s.id,
            s.qi,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=85 AND s.qi>=35 AND e.treasury>=28
             AND (SELECT count(*) FROM dao_pavilions d
                  WHERE d.settlement=s.id AND d.status<>'ruined')<2
           ORDER BY s.qi DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, qi, _treas in sites:
        rng = rng_for(seed, 'dao-pavilion-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        org = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site,),
        ).fetchone()
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-14 WHERE settlement=? AND treasury>=28',
            (site,),
        ).rowcount:
            theme = THEMES[rng.randrange(len(THEMES))]
            cur = db.execute(
                '''INSERT INTO dao_pavilions
                   (settlement,organization,built_year,theme,stele_clarity,condition,status)
                   VALUES(?,?,?,?,?,90,'open')''',
                (site, org[0] if org else None, year, theme, min(100, 62 + qi // 3)),
            )
            pid = cur.lastrowid
            author = db.execute(
                '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=2
                   ORDER BY realm DESC,id LIMIT 1''',
                (site,),
            ).fetchone()
            topic = TOPICS[rng.randrange(len(TOPICS))]
            db.execute(
                '''INSERT INTO dao_pavilion_steles(pavilion,engraved_year,author,topic,clarity)
                   VALUES(?,?,?,?,?)''',
                (pid, year, author[0] if author else None, topic, min(100, 70 + qi // 4)),
            )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            stele_clarity,
            condition,
            gatherings_total,
            visitors_total
        FROM dao_pavilions WHERE status<>'ruined' ORDER BY id'''
    ).fetchall()
    for pid, site, clarity, cond, gatherings, visitors in rows:
        rng = rng_for(seed, 'dao-pavilion-step', pid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        new_cond = min(100, cond + 2) if paid else max(0, cond - 4)
        new_clarity = min(100, clarity + 1) if paid else max(0, clarity - 3)
        if new_cond >= 35 and new_clarity >= 30:
            attendees = db.execute(
                '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=1 AND realm<10
                   ORDER BY realm DESC,id LIMIT 3''',
                (site,),
            ).fetchall()
            if attendees:
                gatherings += 1
                visitors += len(attendees)
                for (person_id,) in attendees:
                    gain = 1 + int(new_clarity >= 78)
                    db.execute(
                        'UPDATE people SET progress=progress+? WHERE id=? AND realm<10',
                        (gain, person_id),
                    )
            if rng.randrange(100) < 12:
                author = db.execute(
                    '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=2
                       ORDER BY realm DESC,id LIMIT 1''',
                    (site,),
                ).fetchone()
                topic = TOPICS[rng.randrange(len(TOPICS))]
                db.execute(
                    '''INSERT INTO dao_pavilion_steles(pavilion,engraved_year,author,topic,clarity)
                       VALUES(?,?,?,?,?)''',
                    (pid, year, author[0] if author else None,
                     topic, min(100, 68 + rng.randrange(25))),
                )
        if new_cond == 0:
            status = 'ruined'
        elif new_cond < 35 or new_clarity < 30:
            status = 'weathered'
        else:
            status = 'open'
        db.execute(
            '''UPDATE dao_pavilions
               SET stele_clarity=?,condition=?,gatherings_total=?,visitors_total=?,status=?
               WHERE id=?''',
            (new_clarity, new_cond, gatherings, visitors, status, pid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'dao-pavilions-enabled'):
        return
    step_pavilions(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for pid, site, oid, theme, clarity, cond, gath, vis, status, yr in page_rows(
        db,
        '''SELECT id,settlement,organization,theme,stele_clarity,condition,
                  gatherings_total,visitors_total,status,built_year
           FROM dao_pavilions ORDER BY gatherings_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Pavilion #{pid} site #{site} org #{oid or "-"} {theme} [{status}] '
            f'| clarity {clarity}% cond {cond}% | {gath} gatherings, {vis} visits | yr {yr}'
        )
