"""Municipal legal codices, promulgated statutes and compliance tracking.

Implements Sections 028, 060 and 076 of the Mandate of Eternity specification:
- Codified municipal law statutes (taxation, road duty, market fairness,
  timber stewardship, night watch)
- Versioned council promulgation and periodic compliance scoring
- Paginated observer inspection for promulgated statutes
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE law_codices(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    domain TEXT NOT NULL CHECK(domain IN (
        'taxation','road_duty','market_fairness','timber_stewardship','night_watch'
    )),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>=1),
    sponsor INTEGER REFERENCES people(id),
    promulgated_year INTEGER NOT NULL,
    compliance INTEGER NOT NULL DEFAULT 70 CHECK(compliance BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','superseded')),
    UNIQUE(settlement,domain,revision)
);
CREATE INDEX law_codices_by_site ON law_codices(settlement,status,domain);
"""

DOMAINS = ('taxation', 'road_duty', 'market_fairness', 'timber_stewardship', 'night_watch')


def step_codices(db, year, seed):
    """Promulgate new municipal statutes and update annual compliance scores."""
    sites = db.execute(
        '''SELECT
            s.id,
            s.shortage,
            c.leader
        FROM settlements s
           JOIN councils c ON c.settlement=s.id
           WHERE s.population>=80 ORDER BY s.id LIMIT 10'''
    ).fetchall()
    for site, shortage, leader in sites:
        rng = rng_for(seed, 'law-codex', site, year)
        if rng.randrange(100) < 20:
            dom = DOMAINS[rng.randrange(len(DOMAINS))]
            latest = db.execute(
                'SELECT id,revision FROM law_codices WHERE settlement=? AND domain=? AND status="active"',
                (site, dom),
            ).fetchone()
            if latest:
                old_id, rev = latest
                if rev < 5:
                    db.execute("UPDATE law_codices SET status='superseded' WHERE id=?", (old_id,))
                    db.execute(
                        '''INSERT INTO law_codices(settlement,domain,revision,sponsor,promulgated_year,compliance,status)
                           VALUES(?,?,?,?,?,72,'active')''',
                        (site, dom, rev + 1, leader, year),
                    )
            else:
                cid = db.execute(
                    '''INSERT INTO law_codices(settlement,domain,revision,sponsor,promulgated_year,compliance,status)
                       VALUES(?,?,1,?,?,70,'active')''',
                    (site, dom, leader, year),
                ).lastrowid
                record(db, year, 'law_codex_promulgated', leader,
                       f'Promulgated {dom} statute #{cid} at settlement #{site}')
        delta = -4 if shortage else rng.randrange(-2, 4)
        db.execute(
            '''UPDATE law_codices SET compliance=max(0,min(100,compliance+?))
               WHERE settlement=? AND status='active' ''',
            (delta, site),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'law-codices-enabled'):
        return
    step_codices(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,settlement,domain,revision,promulgated_year,compliance,status
                 FROM law_codices WHERE settlement=? ORDER BY domain,revision DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,settlement,domain,revision,promulgated_year,compliance,status
                 FROM law_codices ORDER BY settlement,domain,revision DESC'''
        args = ()
    for cid, s_id, dom, rev, yr, comp, status in page_rows(db, sql, args, page):
        print(f'#{cid} site #{s_id} {dom} v{rev} [{status}] | compliance {comp}% | yr {yr}')
