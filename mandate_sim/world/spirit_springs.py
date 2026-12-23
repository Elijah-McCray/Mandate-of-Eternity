"""Natural spirit springs, mineral wells, flow yield, and qi-enrichment cycles.

Implements Sections 018, 052, and 093 of the Mandate of Eternity specification:
- Discovered thermal, mineral, and qi-infused springs near settlements
- Flow rate, purity, overdrawing wear, and natural recharge cycles
- Minor qi-progress benefit for local practitioners drawing from pure springs
- Paginated observer inspection for spirit springs
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE spirit_springs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    discovered_year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('clear_spring','thermal_well','jade_pool','iron_well','mist_fount')),
    flow_rate INTEGER NOT NULL DEFAULT 75 CHECK(flow_rate BETWEEN 0 AND 100),
    purity INTEGER NOT NULL DEFAULT 70 CHECK(purity BETWEEN 0 AND 100),
    uses_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('flowing','low','sealed','dry'))
);
CREATE INDEX spirit_springs_by_site ON spirit_springs(settlement,status,id DESC);
"""

KINDS = ('clear_spring', 'thermal_well', 'jade_pool', 'iron_well', 'mist_fount')


def step_springs(db, year, seed):
    """Discover new spirit springs and update flow, purity, and local usage."""
    sites = db.execute(
        '''SELECT
            id,
            qi
        FROM settlements WHERE qi>=30
             AND (SELECT count(*) FROM spirit_springs s
                  WHERE s.settlement=settlements.id AND s.status<>'dry')<2
           ORDER BY qi DESC,id LIMIT 8'''
    ).fetchall()
    for site, qi in sites:
        rng = rng_for(seed, 'spring-new', site, year)
        if rng.randrange(100) >= 12:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        db.execute(
            '''INSERT INTO spirit_springs(settlement,discovered_year,kind,flow_rate,purity,status)
               VALUES(?,?,?,?,?,'flowing')''',
            (site, year, kind, min(100, 60 + qi // 3), min(100, 58 + qi // 3)),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            flow_rate,
            purity,
            uses_total,
            status
        FROM spirit_springs WHERE status<>'dry' ORDER BY id'''
    ).fetchall()
    for sid, site, flow, purity, uses, status in rows:
        rng = rng_for(seed, 'spring-step', sid, year)
        if status == 'sealed':
            new_flow = min(100, flow + 8)
            new_pur = min(100, purity + 4)
            new_status = 'flowing' if new_flow >= 55 else 'sealed'
            db.execute(
                'UPDATE spirit_springs SET flow_rate=?,purity=?,status=? WHERE id=?',
                (new_flow, new_pur, new_status, sid),
            )
            continue

        draw = 4 + rng.randrange(7)
        new_flow = max(0, min(100, flow - draw + (4 if rng.randrange(100) < 55 else 1)))
        new_pur = max(0, min(100, purity + (2 if new_flow >= 50 else -3)))
        if new_flow >= 35 and new_pur >= 40:
            uses += 1
            practitioner = db.execute(
                '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=1 AND realm<10
                   ORDER BY realm DESC,id LIMIT 1''',
                (site,),
            ).fetchone()
            if practitioner and rng.randrange(100) < 40:
                db.execute(
                    'UPDATE people SET progress=progress+1 WHERE id=? AND realm<10',
                    (practitioner[0],),
                )
        if new_flow == 0:
            new_status = 'dry'
        elif new_flow < 22:
            new_status = 'sealed'
        elif new_flow < 40:
            new_status = 'low'
        else:
            new_status = 'flowing'
        db.execute(
            '''UPDATE spirit_springs SET flow_rate=?,purity=?,uses_total=?,status=?
               WHERE id=?''',
            (new_flow, new_pur, uses, new_status, sid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'spirit-springs-enabled'):
        return
    step_springs(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for sid, site, yr, kind, flow, pur, uses, status in page_rows(
        db,
        '''SELECT id,settlement,discovered_year,kind,flow_rate,purity,uses_total,status
           FROM spirit_springs ORDER BY purity DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Spring #{sid} site #{site} {kind} [{status}] | flow {flow}% purity {pur}% '
            f'| {uses} uses | found {yr}'
        )
