"""Recorded jade slips storing compressed techniques, maps, and sect doctrines.

Implements Sections 047, 055, and 102 of the Mandate of Eternity specification:
- Spirit-imprinted jade slips carved by senior cultivators
- Clarity, remaining impressions/uses, and copy lineage tracking
- Exhaustion and archival retirement when clarity drops to zero
- Paginated observer inspection for jade slips
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE jade_slips(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    author INTEGER REFERENCES people(id),
    inscribed_year INTEGER NOT NULL,
    category TEXT NOT NULL CHECK(category IN ('breath_art','formation_note','herb_atlas','sword_form','route_map')),
    clarity INTEGER NOT NULL DEFAULT 88 CHECK(clarity BETWEEN 0 AND 100),
    uses_remaining INTEGER NOT NULL DEFAULT 12 CHECK(uses_remaining>=0),
    copies_made INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('intact','faded','exhausted'))
);
CREATE INDEX jade_slips_by_site ON jade_slips(settlement,status,id DESC);
"""

CATEGORIES = ('breath_art', 'formation_note', 'herb_atlas', 'sword_form', 'route_map')


def step_slips(db, year, seed):
    """Inscribe new jade slips and record annual consultations and wear."""
    authors = db.execute(
        '''SELECT
            id,
            home
        FROM people WHERE death IS NULL AND realm>=2
           ORDER BY realm DESC,id LIMIT 8'''
    ).fetchall()
    for pid, site in authors:
        rng = rng_for(seed, 'jade-slip-new', pid, year)
        if rng.randrange(100) >= 14:
            continue
        cat = CATEGORIES[rng.randrange(len(CATEGORIES))]
        db.execute(
            '''INSERT INTO jade_slips
               (settlement,author,inscribed_year,category,clarity,uses_remaining,status)
               VALUES(?,?,?,?,88,12,'intact')''',
            (site, pid, year, cat),
        )

    rows = db.execute(
        '''SELECT
            id,
            clarity,
            uses_remaining,
            copies_made
        FROM jade_slips WHERE status<>'exhausted' ORDER BY id'''
    ).fetchall()
    for sid, clarity, uses, copies in rows:
        rng = rng_for(seed, 'jade-slip-step', sid, year)
        if rng.randrange(100) < 42 and uses > 0:
            uses -= 1
            clarity = max(0, clarity - (2 + rng.randrange(4)))
            if rng.randrange(100) < 18 and clarity >= 50:
                copies += 1
        if uses == 0 or clarity == 0:
            status = 'exhausted'
        elif clarity < 45:
            status = 'faded'
        else:
            status = 'intact'
        db.execute(
            '''UPDATE jade_slips
               SET clarity=?,uses_remaining=?,copies_made=?,status=?
               WHERE id=?''',
            (clarity, uses, copies, status, sid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'jade-slips-enabled'):
        return
    step_slips(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for sid, site, auth, yr, cat, clar, uses, copies, status in page_rows(
        db,
        '''SELECT id,settlement,author,inscribed_year,category,clarity,
                  uses_remaining,copies_made,status
           FROM jade_slips ORDER BY clarity DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Slip #{sid} site #{site} auth #{auth or "-"} {cat} [{status}] '
            f'| clarity {clar}% | {uses} uses left, {copies} copies | yr {yr}'
        )
