"""Martial curricula schools, sparring styles, and syllabus mastery tracking.

Implements Section 68 of the Mandate of Eternity specification:
- Models structured martial/body schools (`iron_fist`, `cloud_step`, `polearm`,
  `shield_wall`, `mountain_stance`) distinct from spiritual cultivation sects.
- Tracks enrollment, syllabus tier, reputation, and sparring exchange counts.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE martial_schools(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    style TEXT NOT NULL CHECK(style IN ('iron_fist','cloud_step','polearm','shield_wall','mountain_stance')),
    tier INTEGER NOT NULL DEFAULT 1 CHECK(tier BETWEEN 1 AND 5),
    students INTEGER NOT NULL DEFAULT 6 CHECK(students>=0),
    reputation INTEGER NOT NULL DEFAULT 42 CHECK(reputation BETWEEN 0 AND 100),
    bouts_held INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','renowned','declining','closed'))
);
CREATE INDEX martial_school_by_site ON martial_schools(settlement,status,id DESC);
"""

STYLES = ('iron_fist', 'cloud_step', 'polearm', 'shield_wall', 'mountain_stance')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_schools(db, year, seed):
    """Open local martial schools and advance enrollment, bouts, and reputation."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=70
             AND (SELECT count(*) FROM martial_schools m
                  WHERE m.settlement=settlements.id AND m.status<>'closed')<2
           ORDER BY population DESC,id LIMIT 8'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'martial-school-new', site, year)
        if rng.randrange(100) >= 18:
            continue
        style = STYLES[rng.randrange(len(STYLES))]
        db.execute(
            '''INSERT INTO martial_schools
               (settlement,founded_year,style,tier,students,reputation,status)
               VALUES(?,?,?,1,6,42,'active')''',
            (site, year, style),
        )

    rows = db.execute(
        '''SELECT id,settlement,tier,students,reputation,bouts_held
           FROM martial_schools WHERE status<>'closed' ORDER BY id'''
    ).fetchall()
    for sid, site, tier, studs, rep, bouts in rows:
        rng = rng_for(seed, 'martial-school-step', sid, year)
        enc_bonus = 0
        if _has_table(db, 'resolved_encounters'):
            cnt = db.execute(
                "SELECT count(*) FROM resolved_encounters WHERE settlement=? AND year=? AND kind='sparring_exchange'",
                (site, year),
            ).fetchone()[0]
            enc_bonus = min(6, cnt * 3)
        if rng.randrange(100) < 62:
            bouts += 1
            rep = min(100, rep + 2 + enc_bonus)
            studs = min(40, studs + int(rng.randrange(100) < 35))
            if rep >= tier * 20 + 10 and tier < 5:
                tier += 1
        else:
            rep = max(0, rep - 3)
            studs = max(0, studs - int(rng.randrange(100) < 25))

        if studs == 0 or rep == 0:
            status = 'closed'
        elif rep >= 75 and tier >= 3:
            status = 'renowned'
        elif rep < 30:
            status = 'declining'
        else:
            status = 'active'
        db.execute(
            '''UPDATE martial_schools
               SET tier=?,students=?,reputation=?,bouts_held=?,status=?
               WHERE id=?''',
            (tier, studs, rep, bouts, status, sid),
        )


def step(world, year):
    if not rules.get(world.db, 'combat-schools-enabled'):
        return
    step_schools(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for sid, site, yr, style, tier, studs, rep, bouts, status in page_rows(
        db,
        '''SELECT id,settlement,founded_year,style,tier,students,reputation,bouts_held,status
           FROM martial_schools ORDER BY reputation DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'School #{sid} site #{site} {style} T{tier} [{status}] '
            f'| {studs} students | rep {rep}% | {bouts} bouts | yr {yr}'
        )
