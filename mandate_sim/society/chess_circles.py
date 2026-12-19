"""Weiqi and xiangqi strategy circles fostering scholarly and tactical exchange.

Implements Sections 034, 062, and 085 of the Mandate of Eternity specification:
- Local board-game circles meeting in courtyards and teahouses
- Match tallies, renown, recorded classic games, and continuity tracking
- Synergy with local teahouses when present
- Paginated observer inspection for strategy circles
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE chess_circles(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    members INTEGER NOT NULL DEFAULT 6 CHECK(members>=0),
    renown INTEGER NOT NULL DEFAULT 32 CHECK(renown BETWEEN 0 AND 100),
    matches_total INTEGER NOT NULL DEFAULT 0,
    classic_games INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('lively','quiet','dissolved'))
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


def _has_teahouse(db, settlement):
    """Has teahouse.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'local_teahouses'):
        return False
    return bool(
        db.execute(
            "SELECT 1 FROM local_teahouses WHERE settlement=? AND status='open' LIMIT 1",
            (settlement,),
        ).fetchone()
    )


def step_circles(db, year, seed):
    """Form local strategy circles and record annual matches and classic games."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=60
             AND NOT EXISTS (SELECT 1 FROM chess_circles c WHERE c.settlement=settlements.id)
           ORDER BY population DESC,id LIMIT 8'''
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'chess-circle-new', site, year)
        chance = 26 if _has_teahouse(db, site) else 14
        if rng.randrange(100) >= chance:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO chess_circles(settlement,founded_year,members,renown,status)
               VALUES(?,?,6,32,'lively')''',
            (site, year),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            members,
            renown,
            matches_total,
            classic_games
        FROM chess_circles WHERE status<>'dissolved' ORDER BY id'''
    ).fetchall()
    for cid, site, members, renown, matches, classics in rows:
        rng = rng_for(seed, 'chess-circle-step', cid, year)
        tea = _has_teahouse(db, site)
        if rng.randrange(100) < (66 if tea else 48):
            matches += 1 + rng.randrange(2)
            renown = min(100, renown + 2 + int(tea))
            members = min(30, members + int(rng.randrange(100) < 30))
            if rng.randrange(100) < 12 and renown >= 55:
                classics += 1
        else:
            renown = max(0, renown - 3)
            members = max(0, members - int(rng.randrange(100) < 20))
        status = 'dissolved' if (members == 0 or renown == 0) else (
            'quiet' if renown < 30 else 'lively')
        db.execute(
            '''UPDATE chess_circles
               SET members=?,renown=?,matches_total=?,classic_games=?,status=?
               WHERE id=?''',
            (members, renown, matches, classics, status, cid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'chess-circles-enabled'):
        return
    step_circles(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for cid, site, yr, mem, ren, mat, cls, status in page_rows(
        db,
        '''SELECT id,settlement,founded_year,members,renown,matches_total,classic_games,status
           FROM chess_circles ORDER BY renown DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ChessCircle #{cid} site #{site} [{status}] | {mem} members '
            f'| renown {ren}% | {mat} matches, {cls} classics | yr {yr}'
        )
