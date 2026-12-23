"""Shared meditation halls, seating capacity and collective-practice bonuses.

Implements Sections 048, 072 and 093 of the Mandate of Eternity specification:
- Shared meditation halls built by sects or prosperous settlements
- Capacity, ambient resonance, upkeep, and collective session counts
- Paginated observer inspection for meditation halls
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE meditation_halls(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    organization INTEGER REFERENCES organizations(id),
    opened_year INTEGER NOT NULL,
    seats INTEGER NOT NULL CHECK(seats>0),
    resonance INTEGER NOT NULL DEFAULT 50 CHECK(resonance BETWEEN 0 AND 100),
    condition INTEGER NOT NULL DEFAULT 90 CHECK(condition BETWEEN 0 AND 100),
    sessions_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('open','worn','closed'))
);
CREATE INDEX med_halls_by_site ON meditation_halls(settlement,status,id DESC);
"""


def step_halls(db, year, seed):
    """Open meditation halls in qi-rich settlements and host annual group sessions."""
    sites = db.execute(
        '''SELECT
            s.id,
            s.qi,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=90 AND s.qi>=40 AND e.treasury>=30
             AND (SELECT count(*) FROM meditation_halls m
                  WHERE m.settlement=s.id AND m.status<>'closed')<2
           ORDER BY s.qi DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, qi, _treas in sites:
        rng = rng_for(seed, 'med-hall-new', site, year)
        if rng.randrange(100) >= 22:
            continue
        org = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site,),
        ).fetchone()
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-15 WHERE settlement=? AND treasury>=30',
            (site,),
        ).rowcount:
            db.execute(
                '''INSERT INTO meditation_halls(settlement,organization,opened_year,seats,resonance,condition,status)
                   VALUES(?,?,?,?,?,90,'open')''',
                (site, org[0] if org else None, year, 6 + qi // 15, min(100, 40 + qi // 2)),
            )

    rows = db.execute(
        '''SELECT
            m.id,
            m.settlement,
            m.seats,
            m.resonance,
            m.condition,
            m.sessions_total,
            s.qi
        FROM meditation_halls m JOIN settlements s ON s.id=m.settlement
           WHERE m.status IN ('open','worn') ORDER BY m.id'''
    ).fetchall()
    for hid, site, seats, res, cond, sess, qi in rows:
        paid = bool(db.execute(
            'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=15',
            (site,),
        ).rowcount)
        new_cond = min(100, cond + 2) if paid else max(0, cond - 4)
        new_res = max(0, min(100, (res + qi) // 2 + (1 if paid else -2)))
        hosted = 0
        if new_cond >= 35:
            practitioners = db.execute(
                '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=1 AND realm<10
                   ORDER BY realm DESC,id LIMIT ?''',
                (site, min(4, seats)),
            ).fetchall()
            for (pid,) in practitioners:
                gain = 1 + int(new_res >= 65)
                db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10', (gain, pid))
            hosted = len(practitioners)
        status = 'closed' if new_cond == 0 else ('worn' if new_cond < 35 else 'open')
        db.execute(
            '''UPDATE meditation_halls SET condition=?,resonance=?,sessions_total=?,status=?
               WHERE id=?''',
            (new_cond, new_res, sess + hosted, status, hid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'meditation-halls-enabled'):
        return
    step_halls(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for hid, site, oid, seats, res, cond, sess, status, yr in page_rows(
        db,
        '''SELECT id,settlement,organization,seats,resonance,condition,sessions_total,status,opened_year
           FROM meditation_halls ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'Hall #{hid} site #{site} org #{oid or "-"} [{status}] | {seats} seats '
            f'| res {res}% cond {cond}% | {sess} sessions | yr {yr}'
        )
