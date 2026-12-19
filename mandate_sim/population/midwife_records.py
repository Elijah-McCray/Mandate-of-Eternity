"""Local midwife guilds, natal care logs, and maternal/infant survival tracking.

Implements Sections 036, 054, and 064 of the Mandate of Eternity specification:
- Settlement midwife posts supporting healthy births and neonatal care
- Skill, supply readiness, and herb-garden synergy for care outcomes
- Annual ledger of assisted births and uncomplicated recoveries
- Paginated observer inspection for midwife posts
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE midwife_posts(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    skill INTEGER NOT NULL DEFAULT 64 CHECK(skill BETWEEN 10 AND 100),
    supplies INTEGER NOT NULL DEFAULT 70 CHECK(supplies BETWEEN 0 AND 100),
    births_assisted INTEGER NOT NULL DEFAULT 0,
    safe_outcomes INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','strained','inactive'))
);
"""


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _herb_supply_bonus(db, settlement):
    """Herb supply bonus.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'herb_gardens'):
        return 0
    row = db.execute(
        '''SELECT coalesce(sum(plots),0) FROM herb_gardens
           WHERE settlement=? AND status IN ('thriving','active')''',
        (settlement,),
    ).fetchone()
    return 6 if (row and row[0] >= 4) else (3 if (row and row[0] >= 1) else 0)


def step_midwives(db, year, seed):
    """Establish settlement midwife posts and record annual assisted births."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=55 AND e.treasury>=16
             AND NOT EXISTS (SELECT 1 FROM midwife_posts m WHERE m.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'midwife-new', site, year)
        if rng.randrange(100) >= 26:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO midwife_posts(settlement,opened_year,skill,supplies,status)
               VALUES(?,?,64,70,'active')''',
            (site, year),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            skill,
            supplies,
            births_assisted,
            safe_outcomes
        FROM midwife_posts WHERE status<>'inactive' ORDER BY id'''
    ).fetchall()
    for mid, site, skill, supplies, assisted, safe in rows:
        rng = rng_for(seed, 'midwife-step', mid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=12',
                (site,),
            ).rowcount
        )
        herb = _herb_supply_bonus(db, site)
        new_supplies = max(0, min(100, supplies + (4 if paid else -6) + herb))
        births = 1 + rng.randrange(3)
        chance = min(98, 52 + (skill // 3) + (new_supplies // 5))
        for _ in range(births):
            assisted += 1
            if rng.randrange(100) < chance:
                safe += 1
        new_skill = min(100, skill + int(rng.randrange(100) < 28))
        status = 'inactive' if new_supplies == 0 else (
            'strained' if new_supplies < 30 else 'active')
        db.execute(
            '''UPDATE midwife_posts
               SET skill=?,supplies=?,births_assisted=?,safe_outcomes=?,status=?
               WHERE id=?''',
            (new_skill, new_supplies, assisted, safe, status, mid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'midwife-records-enabled'):
        return
    step_midwives(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for mid, site, yr, skill, sup, assisted, safe, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,skill,supplies,births_assisted,safe_outcomes,status
           FROM midwife_posts ORDER BY births_assisted DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Midwife #{mid} site #{site} [{status}] | skill {skill}% sup {sup}% '
            f'| {safe}/{assisted} safe births | opened {yr}'
        )
