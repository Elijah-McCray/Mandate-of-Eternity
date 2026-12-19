"""Everyday household rituals, minor charms and small serendipitous opportunities.

Implements Section 108 of the Mandate of Eternity specification:
- Recurring everyday social rituals (tea gatherings, ancestor offerings,
  coming-of-age rites, roadside blessings, seasonal lantern vigils)
- Small local opportunities (found stray notes, repaired keepsakes, market tips,
  elder stories) tied to real residents and settlements
- Subtle downstream effects on social bonds, personal reputation, and
  mortal-anchor continuity without creating artificial omniscience
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE everyday_rituals(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN (
        'tea_gathering','ancestor_offering','coming_of_age',
        'roadside_blessing','seasonal_vigil','keepsake_repair'
    )),
    host INTEGER NOT NULL REFERENCES people(id),
    guest INTEGER REFERENCES people(id),
    household INTEGER REFERENCES households(id),
    cost INTEGER NOT NULL DEFAULT 0 CHECK(cost>=0),
    warmth_gain INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL
);
CREATE INDEX rituals_by_site ON everyday_rituals(settlement,year DESC,id DESC);
CREATE INDEX rituals_by_host ON everyday_rituals(host,year DESC,id DESC);
CREATE TABLE small_opportunities(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    finder INTEGER NOT NULL REFERENCES people(id),
    kind TEXT NOT NULL CHECK(kind IN (
        'stray_note','herb_patch','market_tip','elder_story','lucky_salvage'
    )),
    benefit_kind TEXT NOT NULL CHECK(benefit_kind IN (
        'coin','progress','reputation','clue'
    )),
    magnitude INTEGER NOT NULL CHECK(magnitude>0),
    note TEXT NOT NULL
);
CREATE INDEX opportunities_by_site ON small_opportunities(settlement,year DESC,id DESC);
CREATE INDEX opportunities_by_finder ON small_opportunities(finder,year DESC,id DESC);
"""


@dataclass(frozen=True)
class RitualSpec:
    """
     * Ritual spec data and behavior.
    """
    kind: str
    cost: int
    warmth: int
    label: str


RITUAL_SPECS = (
    RitualSpec('tea_gathering', 1, 4, 'shared an afternoon spirit-tea gathering'),
    RitualSpec('ancestor_offering', 1, 3, 'tended the family ancestor shrine'),
    RitualSpec('coming_of_age', 2, 6, 'held a quiet coming-of-age blessing'),
    RitualSpec('roadside_blessing', 1, 3, 'left a travel charm at the town gate'),
    RitualSpec('seasonal_vigil', 1, 4, 'kept an evening seasonal lantern vigil'),
    RitualSpec('keepsake_repair', 1, 5, 'mended a worn household keepsake'),
)


def _table_exists(db, name):
    """
     * Table exists.
     *
     * Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def hold_rituals(db, year, seed):
    """Run a bounded set of everyday rituals across active settlements."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=40 AND shortage=0
           ORDER BY id LIMIT 12'''
    ).fetchall()
    held = 0
    for (site,) in sites:
        rng = rng_for(seed, 'ritual-site', site, year)
        if rng.randrange(100) >= 55:
            continue
        residents = db.execute(
            '''SELECT id FROM people WHERE home=? AND death IS NULL
               AND ?-birth>=14 ORDER BY id LIMIT 20''',
            (site, year),
        ).fetchall()
        if not residents:
            continue
        host = residents[rng.randrange(len(residents))][0]
        guest = None
        if len(residents) > 1:
            candidate = residents[rng.randrange(len(residents))][0]
            if candidate != host:
                guest = candidate
        hh_row = db.execute(
            '''SELECT household FROM household_members
               WHERE person=? AND departed IS NULL LIMIT 1''',
            (host,),
        ).fetchone()
        household = hh_row[0] if hh_row else None
        spec = RITUAL_SPECS[rng.randrange(len(RITUAL_SPECS))]
        if spec.cost and household is not None:
            if not db.execute(
                'UPDATE households SET savings=savings-? WHERE id=? AND savings>=?',
                (spec.cost, household, spec.cost),
            ).rowcount:
                continue
        rid = db.execute(
            '''INSERT INTO everyday_rituals
            (settlement,year,kind,host,guest,household,cost,warmth_gain,note)
            VALUES(?,?,?,?,?,?,?,?,?)''',
            (site, year, spec.kind, host, guest, household, spec.cost, spec.warmth, spec.label),
        ).lastrowid
        # Modest social warmth and optional bond reinforcement
        if guest is not None and _table_exists(db, 'social_bonds'):
            first_p, second_p = (host, guest) if host < guest else (guest, host)
            if not db.execute(
                'SELECT 1 FROM social_bonds WHERE first=? AND second=?',
                (first_p, second_p),
            ).fetchone() and rng.randrange(100) < 22:
                db.execute(
                    'INSERT INTO social_bonds(first,second,kind,since,evaluated) VALUES(?,?,?,?,?)',
                    (first_p, second_p, 'friends', year, year),
                )
                if _table_exists(db, 'bond_history'):
                    db.execute(
                        '''INSERT INTO bond_history(first,second,year,old_kind,new_kind,reason)
                           VALUES(?,?,?,NULL,'friends',?)''',
                        (first_p, second_p, year, f'everyday ritual #{rid} ({spec.kind})'),
                    )
        held += 1
    return held


def trigger_opportunities(db, year, seed):
    """Spawn rare, grounded small opportunities for local residents."""
    sites = db.execute(
        'SELECT id FROM settlements WHERE population>=40 ORDER BY id LIMIT 12'
    ).fetchall()
    found = 0
    kinds = (
        ('stray_note', 'progress', 3, 'found a weathered margin note with breathing cues'),
        ('herb_patch', 'coin', 2, 'spotted a small wild medicinal herb patch near the ridge'),
        ('market_tip', 'coin', 3, 'overheard a timely grain price tip at the crossroads'),
        ('elder_story', 'reputation', 2, 'preserved an elder anecdote about an old lineage'),
        ('lucky_salvage', 'coin', 2, 'recovered usable bronze fittings from a washed-out ditch'),
    )
    for (site,) in sites:
        rng = rng_for(seed, 'small-opp', site, year)
        if rng.randrange(100) >= 40:
            continue
        residents = db.execute(
            '''SELECT id,realm FROM people WHERE home=? AND death IS NULL
               AND ?-birth>=16 ORDER BY id LIMIT 20''',
            (site, year),
        ).fetchall()
        if not residents:
            continue
        finder, realm = residents[rng.randrange(len(residents))]
        okind, bkind, mag, desc = kinds[rng.randrange(len(kinds))]
        if bkind == 'progress' and realm >= 4:
            bkind, mag, desc = 'reputation', 2, 'shared a subtle insight with local juniors'
        db.execute(
            '''INSERT INTO small_opportunities
            (settlement,year,finder,kind,benefit_kind,magnitude,note)
            VALUES(?,?,?,?,?,?,?)''',
            (site, year, finder, okind, bkind, mag, desc),
        )
        if bkind == 'coin':
            db.execute(
                '''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person)
                   DO UPDATE SET amount=personal_savings.amount+excluded.amount''',
                (finder, mag),
            )
        elif bkind == 'progress':
            db.execute(
                'UPDATE people SET progress=progress+? WHERE id=? AND realm<4',
                (mag, finder),
            )
        elif bkind == 'reputation':
            db.execute(
                'UPDATE npc_state SET reputation=min(100,reputation+?) WHERE person=?',
                (mag, finder),
            )
        found += 1
    return found


def step(world, year):
    """
     * Step.
     *
     * Parameters: world, year.
    """
    if not rules.get(world.db, 'everyday-rituals-enabled'):
        return
    seed = int(world.meta('seed'))
    hold_rituals(world.db, year, seed)
    trigger_opportunities(world.db, year, seed)


def inspect(db, site, page=1):
    """
     * Inspect.
     *
     * Parameters: db, site, page.
    """
    for rid, yr, kind, host, guest, cost, note in page_rows(
        db,
        '''SELECT id,year,kind,host,guest,cost,note FROM everyday_rituals
           WHERE settlement=? ORDER BY year DESC,id DESC''',
        (site,),
        page,
    ):
        g = f' with #{guest}' if guest is not None else ''
        print(f'Ritual #{rid} yr {yr} [{kind}] | host #{host}{g} (cost {cost}) | {note}')


def inspect_opportunities(db, site, page=1):
    """
     * Inspect opportunities.
     *
     * Parameters: db, site, page.
    """
    for oid, yr, finder, okind, bkind, mag, note in page_rows(
        db,
        '''SELECT id,year,finder,kind,benefit_kind,magnitude,note FROM small_opportunities
           WHERE settlement=? ORDER BY year DESC,id DESC''',
        (site,),
        page,
    ):
        print(f'#{oid} yr {yr} [{okind}] person #{finder} (+{mag} {bkind}) | {note}')
