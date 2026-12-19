"""Municipal public works: walls, canals, watchtowers, squares and cisterns.

Implements Sections 028, 076 and 106 of the Mandate of Eternity specification:
- Multi-year public-works construction funded from settlement treasuries
- Condition wear, periodic upkeep, and functional benefits (food/infrastructure)
- Clean completion and decommission records
- Paginated observer inspection for active and historical public works
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE public_works(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    kind TEXT NOT NULL CHECK(kind IN (
        'stone_wall','drainage_canal','watchtower','paved_square','cistern'
    )),
    sponsor INTEGER REFERENCES people(id),
    started_year INTEGER NOT NULL,
    completed_year INTEGER,
    cost INTEGER NOT NULL CHECK(cost>0),
    progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
    condition INTEGER NOT NULL DEFAULT 100 CHECK(condition BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('building','active','worn','decommissioned'))
);
CREATE INDEX public_works_by_site ON public_works(settlement,status,id DESC);
"""


@dataclass(frozen=True)
class WorkSpec:
    """Work spec data and behavior."""
    kind: str
    cost: int
    infra_gain: int


SPECS = (
    WorkSpec('stone_wall', 28, 4),
    WorkSpec('drainage_canal', 22, 3),
    WorkSpec('watchtower', 18, 2),
    WorkSpec('paved_square', 16, 2),
    WorkSpec('cistern', 20, 3),
)


def step_works(db, year, seed):
    """Commission new public works, advance construction, and maintain active structures."""
    rows = db.execute(
        '''SELECT
            id,
            settlement,
            kind,
            progress,
            condition,
            status
        FROM public_works WHERE status IN ('building','active','worn') ORDER BY id'''
    ).fetchall()
    spec_map = {s.kind: s for s in SPECS}
    for wid, site, kind, prog, cond, status in rows:
        if status == 'building':
            new_prog = min(100, prog + 35)
            if new_prog >= 100:
                db.execute(
                    "UPDATE public_works SET progress=100,completed_year=?,status='active' WHERE id=?",
                    (year, wid),
                )
                gain = spec_map[kind].infra_gain
                db.execute(
                    'UPDATE settlement_economy SET infrastructure=min(100,infrastructure+?) WHERE settlement=?',
                    (gain, site),
                )
                record(db, year, 'public_work_completed', None,
                       f'Completed {kind} (#{wid}) at settlement #{site} (+{gain} infrastructure)')
            else:
                db.execute('UPDATE public_works SET progress=? WHERE id=?', (new_prog, wid))
        else:
            paid = bool(db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=15',
                (site,),
            ).rowcount)
            new_cond = min(100, cond + 1) if paid else max(0, cond - 4)
            new_status = 'decommissioned' if new_cond == 0 else (
                'worn' if new_cond < 35 else 'active')
            db.execute(
                'UPDATE public_works SET condition=?,status=? WHERE id=?',
                (new_cond, new_status, wid),
            )

    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=120 AND s.shortage=0 AND e.treasury>=45
             AND NOT EXISTS (SELECT 1 FROM public_works w
                             WHERE w.settlement=s.id AND w.status='building')
             AND (SELECT count(*) FROM public_works w
                  WHERE w.settlement=s.id AND w.status IN ('active','worn'))<4
           ORDER BY e.treasury DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'pub-work', site, year)
        if rng.randrange(100) >= 24:
            continue
        spec = SPECS[rng.randrange(len(SPECS))]
        if not db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (spec.cost, site, spec.cost + 15),
        ).rowcount:
            continue
        leader = db.execute(
            'SELECT leader FROM councils WHERE settlement=?', (site,)
        ).fetchone()
        db.execute(
            '''INSERT INTO public_works(settlement,kind,sponsor,started_year,cost,progress,condition,status)
               VALUES(?,?,?,?,?,30,100,'building')''',
            (site, spec.kind, leader[0] if leader else None, year, spec.cost),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'public-works-enabled'):
        return
    step_works(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,settlement,kind,started_year,completed_year,progress,condition,status
                 FROM public_works WHERE settlement=? ORDER BY id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,settlement,kind,started_year,completed_year,progress,condition,status
                 FROM public_works ORDER BY id DESC'''
        args = ()
    for wid, s_id, kind, syr, cyr, prog, cond, status in page_rows(db, sql, args, page):
        tail = f'done {cyr}' if cyr is not None else f'{prog}% built'
        print(f'#{wid} site #{s_id} {kind} [{status}] | {tail} | cond {cond}% | started {syr}')
