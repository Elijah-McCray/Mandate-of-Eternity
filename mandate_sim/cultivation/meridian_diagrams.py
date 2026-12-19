"""Anatomical meridian diagrams, circulation models and scholarly revisions.

Implements Sections 012, 042 and 047 of the Mandate of Eternity specification:
- Documented meridian diagrams mapping channel paths and dantian gates
- Revision lineage tracking accuracy, efficiency, and strain reduction notes
- Adoption by local healers and cultivation instructors
- Paginated observer inspection for meridian diagrams
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE meridian_diagrams(
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    model_type TEXT NOT NULL CHECK(model_type IN (
        'twelve_vessel','dual_loop','spine_gate','breath_spiral','vessel_web'
    )),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>=1),
    parent INTEGER REFERENCES meridian_diagrams(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    author INTEGER NOT NULL REFERENCES people(id),
    created_year INTEGER NOT NULL,
    accuracy INTEGER NOT NULL CHECK(accuracy BETWEEN 15 AND 100),
    strain_offset INTEGER NOT NULL CHECK(strain_offset BETWEEN 0 AND 12),
    status TEXT NOT NULL CHECK(status IN ('active','superseded'))
);
CREATE INDEX meridian_diag_by_site ON meridian_diagrams(settlement,status,id DESC);
"""

MODELS = ('twelve_vessel', 'dual_loop', 'spine_gate', 'breath_spiral', 'vessel_web')


def step_diagrams(db, year, seed):
    """Author foundational meridian diagrams and revise them from practice experience."""
    sites = db.execute(
        '''SELECT home FROM people WHERE death IS NULL AND realm>=1 AND home IS NOT NULL
           GROUP BY home HAVING count(*)>=1 ORDER BY home LIMIT 8'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'meridian-diag', site, year)
        if rng.randrange(100) >= 22:
            continue
        author = db.execute(
            '''SELECT
                id,
                comprehension,
                realm
            FROM people
               WHERE home=? AND death IS NULL AND realm>=1
               ORDER BY comprehension+realm*8 DESC,id LIMIT 1''',
            (site,),
        ).fetchone()
        if not author:
            continue
        aid, comp, realm = author
        existing = db.execute(
            '''SELECT
                id,
                title,
                model_type,
                revision,
                accuracy,
                strain_offset
            FROM meridian_diagrams WHERE settlement=? AND status='active'
               ORDER BY id DESC LIMIT 1''',
            (site,),
        ).fetchone()
        if not existing:
            mtype = MODELS[rng.randrange(len(MODELS))]
            title = f'{mtype.replace("_", " ").title()} Chart (Site #{site})'
            acc = max(25, min(80, 35 + comp // 3 + realm * 5))
            off = max(0, min(8, acc // 15))
            did = db.execute(
                '''INSERT INTO meridian_diagrams
                   (title,model_type,revision,parent,settlement,author,created_year,accuracy,strain_offset,status)
                   VALUES(?,?,1,NULL,?,?,?,?,?,'active')''',
                (title, mtype, site, aid, year, acc, off),
            ).lastrowid
            record(db, year, 'meridian_diagram_drawn', aid,
                   f'Drew {title} (#{did}, accuracy {acc}%) at settlement #{site}')
        elif existing[3] < 6:
            pid, title, mtype, rev, acc, off = existing
            new_acc = min(100, acc + 3 + rng.randrange(5))
            new_off = min(12, off + int(new_acc >= acc + 5))
            db.execute("UPDATE meridian_diagrams SET status='superseded' WHERE id=?", (pid,))
            db.execute(
                '''INSERT INTO meridian_diagrams
                   (title,model_type,revision,parent,settlement,author,created_year,accuracy,strain_offset,status)
                   VALUES(?,?,?,?,?,?,?,?,?,'active')''',
                (title, mtype, rev + 1, pid, site, aid, year, new_acc, new_off),
            )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'meridian-diagrams-enabled'):
        return
    step_diagrams(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,title,model_type,revision,accuracy,strain_offset,status,created_year
                 FROM meridian_diagrams WHERE settlement=? ORDER BY created_year DESC,id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,title,model_type,revision,accuracy,strain_offset,status,created_year
                 FROM meridian_diagrams ORDER BY created_year DESC,id DESC'''
        args = ()
    for did, title, mtype, rev, acc, off, status, yr in page_rows(db, sql, args, page):
        print(
            f'#{did} {title} v{rev} [{status}] | {mtype} | acc {acc}% '
            f'| strain -{off} | yr {yr}'
        )
