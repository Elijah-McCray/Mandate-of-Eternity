"""Sect infirmaries for cultivation backlash, meridian injuries, and recovery care.

Implements Sections 044, 063, and 088 of the Mandate of Eternity specification:
- Dedicated sect infirmaries with beds, herbal stock, and assigned healers
- Annual intake of injured or strained practitioners, treatment, and discharge logs
- Condition wear, treasury upkeep, and recovery outcomes tied to herb availability
- Paginated observer inspection for infirmaries and treatment records
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE sect_infirmaries(
    id INTEGER PRIMARY KEY,
    organization INTEGER NOT NULL UNIQUE REFERENCES organizations(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    beds INTEGER NOT NULL CHECK(beds>0),
    herb_stock INTEGER NOT NULL DEFAULT 12 CHECK(herb_stock>=0),
    readiness INTEGER NOT NULL DEFAULT 80 CHECK(readiness BETWEEN 0 AND 100),
    patients_treated INTEGER NOT NULL DEFAULT 0,
    recoveries INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','strained','closed'))
);
CREATE TABLE infirmary_cases(
    id INTEGER PRIMARY KEY,
    infirmary INTEGER NOT NULL REFERENCES sect_infirmaries(id),
    person INTEGER NOT NULL REFERENCES people(id),
    admitted_year INTEGER NOT NULL,
    ailment TEXT NOT NULL CHECK(ailment IN ('meridian_strain','qi_deviation','breakthrough_wound','poison_residue','exhaustion')),
    severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 5),
    outcome TEXT NOT NULL CHECK(outcome IN ('admitted','recovered','stabilized','chronic','lost')),
    resolved_year INTEGER
);
CREATE INDEX infirmary_cases_by_ward ON infirmary_cases(infirmary,outcome,id DESC);
CREATE INDEX infirmary_cases_by_person ON infirmary_cases(person,admitted_year DESC);
"""

AILMENTS = (
    'meridian_strain',
    'qi_deviation',
    'breakthrough_wound',
    'poison_residue',
    'exhaustion',
)


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _herb_bonus(db, settlement):
    """Herb bonus.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'herb_gardens'):
        return 0
    row = db.execute(
        '''SELECT coalesce(sum(CASE WHEN status='thriving' THEN 3 WHEN status='active' THEN 2 ELSE 0 END),0)
           FROM herb_gardens WHERE settlement=?''',
        (settlement,),
    ).fetchone()
    return min(6, row[0] if row else 0)


def step_infirmaries(db, year, seed):
    """Found sect infirmaries, replenish herbal stock, and treat annual cases."""
    orgs = db.execute(
        '''SELECT
            o.id,
            o.home,
            e.treasury
        FROM organizations o
           JOIN settlements s ON s.id=o.home
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE o.dissolved IS NULL AND s.population>=70 AND e.treasury>=28
             AND NOT EXISTS (SELECT 1 FROM sect_infirmaries i WHERE i.organization=o.id)
           ORDER BY s.population DESC,o.id LIMIT 6'''
    ).fetchall()
    for oid, site, _treas in orgs:
        rng = rng_for(seed, 'sect-infirmary-new', oid, year)
        if rng.randrange(100) >= 24:
            continue
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-14 WHERE settlement=? AND treasury>=28',
            (site,),
        ).rowcount:
            db.execute(
                '''INSERT OR IGNORE INTO sect_infirmaries
                   (organization,settlement,founded_year,beds,herb_stock,readiness,status)
                   VALUES(?,?,?,6,14,82,'active')''',
                (oid, site, year),
            )

    wards = db.execute(
        '''SELECT
            i.id,
            i.organization,
            i.settlement,
            i.beds,
            i.herb_stock,
            i.readiness,
            i.patients_treated,
            i.recoveries
        FROM sect_infirmaries i
           JOIN organizations o ON o.id=i.organization
           WHERE o.dissolved IS NULL AND i.status IN ('active','strained')
           ORDER BY i.id'''
    ).fetchall()
    for iid, oid, site, beds, stock, ready, treated, recovered in wards:
        rng = rng_for(seed, 'sect-infirmary-step', iid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        restock = _herb_bonus(db, site) + (2 if paid else 0)
        new_stock = max(0, min(60, stock + restock))
        new_ready = min(100, ready + 3) if paid else max(0, ready - 5)

        open_cases = db.execute(
            '''SELECT
                c.id,
                c.person,
                c.severity
            FROM infirmary_cases c
               JOIN people p ON p.id=c.person
               WHERE c.infirmary=? AND c.outcome='admitted' AND p.death IS NULL
               ORDER BY c.id''',
            (iid,),
        ).fetchall()
        for cid, pid, sev in open_cases:
            cost = 1 if sev <= 2 else 2
            use_herbs = new_stock >= cost
            if use_herbs:
                new_stock -= cost
            chance = 40 + (new_ready // 3) + (18 if use_herbs else -10) - (sev * 7)
            roll = rng.randrange(100)
            if roll < max(12, min(92, chance)):
                outcome = 'recovered'
                recovered += 1
                db.execute(
                    'UPDATE people SET progress=progress+1 WHERE id=? AND death IS NULL AND realm<10',
                    (pid,),
                )
            elif roll < 82:
                outcome = 'stabilized'
            elif sev >= 4 and not use_herbs:
                outcome = 'chronic'
            else:
                outcome = 'stabilized'
            db.execute(
                'UPDATE infirmary_cases SET outcome=?,resolved_year=? WHERE id=?',
                (outcome, year, cid),
            )

        candidates = db.execute(
            '''SELECT p.id FROM people p
               JOIN memberships m ON m.person=p.id
               WHERE m.organization=? AND p.death IS NULL AND p.realm>=1
               ORDER BY p.realm DESC,p.id LIMIT ?''',
            (oid, beds),
        ).fetchall()
        admitted_now = 0
        for (pid,) in candidates:
            if admitted_now >= max(1, beds // 2):
                break
            if rng.randrange(100) >= 28:
                continue
            ailment = AILMENTS[rng.randrange(len(AILMENTS))]
            severity = 1 + rng.randrange(5)
            db.execute(
                '''INSERT INTO infirmary_cases(infirmary,person,admitted_year,ailment,severity,outcome)
                   VALUES(?,?,?,?,?,'admitted')''',
                (iid, pid, year, ailment, severity),
            )
            treated += 1
            admitted_now += 1

        if new_ready == 0:
            status = 'closed'
        elif new_ready < 40 or new_stock < 3:
            status = 'strained'
        else:
            status = 'active'
        db.execute(
            '''UPDATE sect_infirmaries
               SET herb_stock=?,readiness=?,patients_treated=?,recoveries=?,status=?
               WHERE id=?''',
            (new_stock, new_ready, treated, recovered, status, iid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'sect-infirmaries-enabled'):
        return
    step_infirmaries(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for iid, oid, site, beds, stock, ready, treated, rec, status, yr in page_rows(
        db,
        '''SELECT id,organization,settlement,beds,herb_stock,readiness,patients_treated,recoveries,status,founded_year
           FROM sect_infirmaries ORDER BY patients_treated DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Infirmary #{iid} org #{oid} site #{site} [{status}] | {beds} beds | herbs {stock} '
            f'| ready {ready}% | {rec}/{treated} recovered | founded {yr}'
        )
