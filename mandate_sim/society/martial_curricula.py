"""Formalized martial curricula, tiered cohorts and intellectual genealogy.

Implements Section 068 of the Mandate of Eternity specification:
- Multi-tier martial/cultivation curricula authored by senior instructors
- Cohort enrollment, attendance/exam scoring, and graduation records
- Lineage continuity tracking pass rates and curriculum inheritance
- Paginated observer inspection for curricula and graduating cohorts
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE martial_curricula(
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    organization INTEGER NOT NULL REFERENCES organizations(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    author INTEGER NOT NULL REFERENCES people(id),
    tier INTEGER NOT NULL CHECK(tier BETWEEN 1 AND 4),
    founded_year INTEGER NOT NULL,
    enrolled_total INTEGER NOT NULL DEFAULT 0,
    graduated_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','retired'))
);
CREATE INDEX martial_curr_by_org ON martial_curricula(organization,status,id DESC);
CREATE TABLE martial_cohorts(
    id INTEGER PRIMARY KEY,
    curriculum INTEGER NOT NULL REFERENCES martial_curricula(id),
    year INTEGER NOT NULL,
    student INTEGER NOT NULL REFERENCES people(id),
    score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('graduated','deferred','withdrawn'))
);
CREATE INDEX martial_cohorts_by_curr ON martial_cohorts(curriculum,year DESC,id DESC);
"""

TITLES = (
    'Five-Breath Stance Syllabus',
    'Clear Step Conditioning Manual',
    'Iron Meridian Drill Course',
    'Still Palm Forms Canon',
    'Mountain Gate Foundation Primer',
)


def step_curricula(db, year, seed):
    """Establish martial curricula in active sects and graduate eligible cohorts."""
    orgs = db.execute(
        '''SELECT
            id,
            home,
            leader
        FROM organizations
           WHERE kind='sect' AND dissolved IS NULL AND leader IS NOT NULL
           ORDER BY id LIMIT 10'''
    ).fetchall()
    for oid, site, leader in orgs:
        rng = rng_for(seed, 'martial-curr', oid, year)
        curr = db.execute(
            '''SELECT
                id,
                title,
                tier,
                enrolled_total,
                graduated_total
            FROM martial_curricula
               WHERE organization=? AND status='active' ORDER BY id DESC LIMIT 1''',
            (oid,),
        ).fetchone()
        if not curr and rng.randrange(100) < 25:
            title = f'{TITLES[rng.randrange(len(TITLES))]} (Sect #{oid})'
            tier = 1 + rng.randrange(3)
            cid = db.execute(
                '''INSERT INTO martial_curricula
                (title,organization,settlement,author,tier,founded_year,status)
                VALUES(?,?,?,?,?,?,'active')''',
                (title, oid, site, leader, tier, year),
            ).lastrowid
            record(db, year, 'martial_curriculum_opened', leader,
                   f'Opened {title} (#{cid}, tier {tier}) at settlement #{site}')
            curr = (cid, title, tier, 0, 0)
        if not curr or rng.randrange(100) >= 40:
            continue
        cid, _title, tier, enr_tot, grad_tot = curr
        students = db.execute(
            '''SELECT
                p.id,
                p.comprehension,
                p.strength
            FROM people p
               WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 14 AND 35
                 AND NOT EXISTS (SELECT 1 FROM martial_cohorts c
                                 WHERE c.curriculum=? AND c.student=p.id AND c.outcome='graduated')
               ORDER BY p.comprehension+p.strength DESC,p.id LIMIT 3''',
            (site, year, cid),
        ).fetchall()
        grads = 0
        for pid, comp, strength in students:
            score = max(10, min(100, (comp + strength) // 2 +
                        rng.randrange(-12, 18) - (tier - 1) * 6))
            outcome = 'graduated' if score >= 55 else ('deferred' if score >= 35 else 'withdrawn')
            db.execute(
                '''INSERT INTO martial_cohorts(curriculum,year,student,score,outcome)
                   VALUES(?,?,?,?,?)''',
                (cid, year, pid, score, outcome),
            )
            if outcome == 'graduated':
                grads += 1
        if students:
            db.execute(
                'UPDATE martial_curricula SET enrolled_total=?,graduated_total=? WHERE id=?',
                (enr_tot + len(students), grad_tot + grads, cid),
            )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'martial-curricula-enabled'):
        return
    step_curricula(world.db, year, int(world.meta('seed')))


def inspect(db, org_id=None, page=1):
    """Inspect.

    Parameters: db, org_id, page.
    """
    if org_id is not None:
        sql = '''SELECT id,title,organization,tier,enrolled_total,graduated_total,status,founded_year
                 FROM martial_curricula WHERE organization=? ORDER BY id DESC'''
        args = (org_id,)
    else:
        sql = '''SELECT id,title,organization,tier,enrolled_total,graduated_total,status,founded_year
                 FROM martial_curricula ORDER BY id DESC'''
        args = ()
    for cid, title, oid, tier, enr, grad, status, yr in page_rows(db, sql, args, page):
        print(
            f'#{cid} {title} [{status}] | org #{oid} T{tier} '
            f'| {grad}/{enr} graduated | yr {yr}'
        )
