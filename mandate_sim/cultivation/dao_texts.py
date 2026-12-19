"""Dao treatises, commentary chains and intellectual transmission.

Implements Sections 046, 047 and 102 of the Mandate of Eternity specification:
- Authored philosophical/Dao treatises tied to living thinkers
- Multi-generation commentary chains citing earlier foundational texts
- Reader resonance counts and scholarly clarity metrics
- Paginated observer inspection for treatises and commentaries
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE dao_treatises(
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    theme TEXT NOT NULL CHECK(theme IN (
        'stillness','flow','balance','impermanence','vessel','harmony'
    )),
    author INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    parent_text INTEGER REFERENCES dao_treatises(id),
    written_year INTEGER NOT NULL,
    clarity INTEGER NOT NULL CHECK(clarity BETWEEN 15 AND 100),
    commentaries INTEGER NOT NULL DEFAULT 0,
    readers INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX dao_treatises_by_site ON dao_treatises(settlement,written_year DESC,id DESC);
"""

THEMES = ('stillness', 'flow', 'balance', 'impermanence', 'vessel', 'harmony')


def step_texts(db, year, seed):
    """Author new Dao treatises or write commentaries building on existing works."""
    scholars = db.execute(
        '''SELECT
            id,
            home,
            comprehension,
            realm
        FROM people
           WHERE death IS NULL AND home IS NOT NULL AND ?-birth>=24 AND comprehension>=55
           ORDER BY realm DESC,comprehension DESC,id LIMIT 10''',
        (year,),
    ).fetchall()
    for pid, site, comp, realm in scholars:
        rng = rng_for(seed, 'dao-text', pid, year)
        if rng.randrange(100) >= 18:
            continue
        parent = db.execute(
            'SELECT id,theme,title FROM dao_treatises WHERE settlement=? ORDER BY clarity DESC,id DESC LIMIT 1',
            (site,),
        ).fetchone()
        if parent and rng.randrange(100) < 55:
            parent_id, theme, ptitle = parent
            title = f'Commentary on {ptitle}'[:100]
            clarity = max(25, min(100, 40 + comp // 2 + realm * 5 + rng.randrange(-6, 10)))
            tid = db.execute(
                '''INSERT INTO dao_treatises(title,theme,author,settlement,parent_text,written_year,clarity)
                   VALUES(?,?,?,?,?,?,?)''',
                (title, theme, pid, site, parent_id, year, clarity),
            ).lastrowid
            db.execute(
                'UPDATE dao_treatises SET commentaries=commentaries+1,readers=readers+1 WHERE id=?',
                (parent_id,),
            )
            record(db, year, 'dao_commentary_written', pid, f'Wrote {title} (#{tid})')
        else:
            theme = THEMES[rng.randrange(len(THEMES))]
            title = f'Notes on {theme.title()} ({year})'
            clarity = max(20, min(100, 35 + comp // 2 + realm * 5 + rng.randrange(-8, 12)))
            tid = db.execute(
                '''INSERT INTO dao_treatises(title,theme,author,settlement,parent_text,written_year,clarity)
                   VALUES(?,?,?,?,NULL,?,?)''',
                (title, theme, pid, site, year, clarity),
            ).lastrowid
            record(db, year, 'dao_treatise_written', pid, f'Authored {title} (#{tid})')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'dao-texts-enabled'):
        return
    step_texts(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,title,theme,author,parent_text,written_year,clarity,commentaries,readers
                 FROM dao_treatises WHERE settlement=? ORDER BY written_year DESC,id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,title,theme,author,parent_text,written_year,clarity,commentaries,readers
                 FROM dao_treatises ORDER BY written_year DESC,id DESC'''
        args = ()
    for tid, title, theme, auth, parent, yr, clar, comms, rdrs in page_rows(db, sql, args, page):
        pnote = f'<-#{parent}' if parent is not None else 'original'
        print(
            f'#{tid} {title} ({theme}, {pnote}) | author #{auth} yr {yr} '
            f'| clarity {clar} | {comms} comm / {rdrs} readers'
        )
