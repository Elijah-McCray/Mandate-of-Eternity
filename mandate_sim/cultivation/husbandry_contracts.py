"""Spirit-beast husbandry service contracts and handler-bond tracking.

Implements Section 100 of the Mandate of Eternity specification:
- Assigns tamed mounts/beasts from active `beast_pens` to courier, hauling,
  or watch-patrol contracts with explicit trust and fatigue accounting.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE husbandry_assignments(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    pen INTEGER REFERENCES beast_pens(id),
    started_year INTEGER NOT NULL,
    duty TEXT NOT NULL CHECK(duty IN ('courier','hauling','patrol','plowing')),
    trust INTEGER NOT NULL DEFAULT 68 CHECK(trust BETWEEN 0 AND 100),
    missions_completed INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','resting','ended'))
);
CREATE INDEX husb_by_site ON husbandry_assignments(settlement,status,id DESC);
"""

DUTIES = ('courier', 'hauling', 'patrol', 'plowing')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_husbandry(db, year, seed):
    """Assign beast-pen stock to working contracts and update trust/completion."""
    if _has_table(db, 'beast_pens'):
        pens = db.execute(
            '''SELECT id,settlement FROM beast_pens
               WHERE status IN ('thriving','steady') AND headcount>=2
               ORDER BY headcount DESC,id LIMIT 8'''
        ).fetchall()
        for pen_id, site in pens:
            exists = db.execute(
                "SELECT 1 FROM husbandry_assignments WHERE pen=? AND status IN ('active','resting')",
                (pen_id,),
            ).fetchone()
            if exists:
                continue
            rng = rng_for(seed, 'husb-new', pen_id, year)
            duty = DUTIES[rng.randrange(len(DUTIES))]
            db.execute(
                '''INSERT INTO husbandry_assignments
                   (settlement,pen,started_year,duty,trust,status)
                   VALUES(?,?,?,?,68,'active')''',
                (site, pen_id, year, duty),
            )

    rows = db.execute(
        '''SELECT id,settlement,pen,trust,missions_completed,status
           FROM husbandry_assignments WHERE status IN ('active','resting') ORDER BY id'''
    ).fetchall()
    for hid, site, pen_id, trust, done, status in rows:
        rng = rng_for(seed, 'husb-step', hid, year)
        if pen_id is not None and _has_table(db, 'beast_pens'):
            alive = db.execute(
                "SELECT headcount,fodder FROM beast_pens WHERE id=? AND status<>'empty'",
                (pen_id,),
            ).fetchone()
            if not alive or alive[0] < 1:
                db.execute("UPDATE husbandry_assignments SET status='ended' WHERE id=?", (hid,))
                continue
            fodder = alive[1]
        else:
            fodder = 50

        if status == 'resting':
            trust = min(100, trust + 6)
            new_status = 'active' if (trust >= 60 and fodder >= 40) else 'resting'
        elif fodder < 28:
            trust = max(0, trust - 6)
            new_status = 'resting'
        else:
            done += 1
            trust = min(100, trust + int(rng.randrange(100) < 40))
            new_status = 'active'
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+1 WHERE settlement=?',
                (site,),
            )
        db.execute(
            '''UPDATE husbandry_assignments
               SET trust=?,missions_completed=?,status=? WHERE id=?''',
            (trust, done, new_status, hid),
        )


def step(world, year):
    if not rules.get(world.db, 'husbandry-contracts-enabled'):
        return
    step_husbandry(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for hid, site, pen_id, yr, duty, trust, done, status in page_rows(
        db,
        '''SELECT id,settlement,pen,started_year,duty,trust,missions_completed,status
           FROM husbandry_assignments ORDER BY missions_completed DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Assign #{hid} site #{site} pen #{pen_id or "-"} {duty} [{status}] '
            f'| trust {trust}% | {done} missions | yr {yr}'
        )
