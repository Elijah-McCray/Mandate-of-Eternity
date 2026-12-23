"""Tribulation byproducts, elemental remnants and local collection.

Implements Section 089 of the Mandate of Eternity specification:
- Rare materialized byproducts left behind by high-realm breakthroughs and setbacks
- Purity, elemental aspect, weathering decay and local discovery visibility
- Collection into local settlement/cultivator hands for cultivation or crafting boosts
- Paginated observer inspection distinguishing undiscovered vs collected remnants
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE tribulation_byproducts(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    source_person INTEGER NOT NULL REFERENCES people(id),
    source_event INTEGER REFERENCES events(id),
    realm_target INTEGER NOT NULL CHECK(realm_target>=1),
    created_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN (
        'thunder_crystal','ash_glass','calm_dew','void_shale','ember_core'
    )),
    purity INTEGER NOT NULL CHECK(purity BETWEEN 1 AND 100),
    units INTEGER NOT NULL CHECK(units>0),
    remaining INTEGER NOT NULL CHECK(remaining>=0 AND remaining<=units),
    collector INTEGER REFERENCES people(id),
    collected_year INTEGER,
    status TEXT NOT NULL CHECK(status IN ('unclaimed','collected','weathered'))
);
CREATE INDEX byproducts_by_site ON tribulation_byproducts(settlement,status,id DESC);
CREATE INDEX byproducts_by_collector ON tribulation_byproducts(collector,collected_year DESC);
CREATE TABLE byproduct_uses(
    id INTEGER PRIMARY KEY,
    byproduct INTEGER NOT NULL REFERENCES tribulation_byproducts(id),
    year INTEGER NOT NULL,
    person INTEGER NOT NULL REFERENCES people(id),
    purpose TEXT NOT NULL CHECK(purpose IN ('cultivation','refinement','study')),
    units INTEGER NOT NULL CHECK(units>0),
    effect_gain INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX byproduct_uses_by_item ON byproduct_uses(byproduct,year DESC);
"""


@dataclass(frozen=True)
class ByproductSpec:
    """Byproduct spec data and behavior."""
    kind: str
    life: int
    base_units: int
    label: str


SPECS = (
    ByproductSpec('thunder_crystal', 18, 2, 'storm-forged lightning crystal'),
    ByproductSpec('ash_glass', 24, 2, 'vitrified tribulation ash glass'),
    ByproductSpec('calm_dew', 10, 3, 'condensed qi-settling dew'),
    ByproductSpec('void_shale', 30, 1, 'fractured spatial shale flake'),
    ByproductSpec('ember_core', 14, 2, 'residual tribulation ember core'),
)


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def harvest_breakthroughs(db, year, seed):
    """Materialize rare byproducts from current-year breakthrough and setback events."""
    rows = db.execute(
        '''SELECT
            e.id,
            e.person,
            e.kind,
            p.home,
            p.realm
        FROM events e
           JOIN people p ON p.id=e.person
           WHERE e.year=? AND e.kind IN ('breakthrough','tribulation_setback')
             AND p.home IS NOT NULL AND p.realm>=1
           ORDER BY e.id LIMIT 20''',
        (year,),
    ).fetchall()
    created = 0
    for ev_id, pid, ekind, site, realm in rows:
        if db.execute(
            'SELECT 1 FROM tribulation_byproducts WHERE source_event=?', (ev_id,)
        ).fetchone():
            continue
        rng = rng_for(seed, 'byproduct-spawn', ev_id, year)
        chance = 45 if ekind == 'breakthrough' else 30
        if rng.randrange(100) >= chance:
            continue
        spec = SPECS[rng.randrange(len(SPECS))]
        purity = max(15, min(100, 30 + realm * 12 + rng.randrange(-10, 18)))
        units = spec.base_units + int(realm >= 3)
        bid = db.execute(
            '''INSERT INTO tribulation_byproducts
            (settlement,source_person,source_event,realm_target,created_year,expires_year,
             kind,purity,units,remaining,status)
            VALUES(?,?,?,?,?,?,?,?,?,?,'unclaimed')''',
            (site, pid, ev_id, realm, year, year + spec.life, spec.kind, purity, units, units),
        ).lastrowid
        detail = f'Tribulation left {units} {spec.kind} (#{bid}, purity {purity}) near settlement #{site}'
        record(db, year, 'byproduct_formed', pid, detail)
        if purity >= 65 and _table_exists(db, 'news_notices'):
            from mandate_sim.society import news
            news.add_notice(db, year, site, 'discovery', detail, lifetime=6)
        created += 1
    return created


def collect_and_decay(db, year, seed):
    """Expire weathered remnants and let local cultivators collect and apply unclaimed stock."""
    weathered = db.execute(
        '''SELECT
            id,
            settlement,
            remaining
        FROM tribulation_byproducts
           WHERE status='unclaimed' AND expires_year<=? ORDER BY id''',
        (year,),
    ).fetchall()
    for bid, _site, _rem in weathered:
        db.execute(
            "UPDATE tribulation_byproducts SET status='weathered',remaining=0 WHERE id=?",
            (bid,),
        )

    unclaimed = db.execute(
        '''SELECT
            id,
            settlement,
            kind,
            purity,
            remaining
        FROM tribulation_byproducts
           WHERE status='unclaimed' AND remaining>0 AND expires_year>?
           ORDER BY purity DESC,id LIMIT 15''',
        (year,),
    ).fetchall()
    collected = 0
    for bid, site, kind, purity, rem in unclaimed:
        finder = db.execute(
            '''SELECT
                id,
                realm
            FROM people WHERE home=? AND death IS NULL AND realm>=1
               ORDER BY realm DESC,comprehension DESC,id LIMIT 1''',
            (site,),
        ).fetchone()
        if not finder:
            continue
        rng = rng_for(seed, 'byproduct-collect', bid, year)
        if rng.randrange(100) >= 45:
            continue
        fid, realm = finder
        gain = max(2, purity // 15)
        db.execute(
            '''UPDATE tribulation_byproducts SET status='collected',collector=?,collected_year=?,
               remaining=0 WHERE id=?''',
            (fid, year, bid),
        )
        db.execute(
            '''INSERT INTO byproduct_uses(byproduct,year,person,purpose,units,effect_gain)
               VALUES(?,?,?,'cultivation',?,?)''',
            (bid, year, fid, rem, gain),
        )
        if realm < 10:
            db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10', (gain, fid))
        record(
            db, year, 'byproduct_collected', fid,
            f'Collected {rem} {kind} (#{bid}, purity {purity}) for +{gain} practice insight',
        )
        collected += 1
    return collected


def site_signal_count(db, site):
    """Return count of unclaimed byproducts near `site` (feeds convergence queries)."""
    if not _table_exists(db, 'tribulation_byproducts'):
        return 0
    return db.execute(
        "SELECT count(*) FROM tribulation_byproducts WHERE settlement=? AND status='unclaimed'",
        (site,),
    ).fetchone()[0]


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'byproducts-enabled'):
        return
    seed = int(world.meta('seed'))
    harvest_breakthroughs(world.db, year, seed)
    collect_and_decay(world.db, year, seed)


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for bid, kind, purity, rem, units, yr, exp, status, collector in page_rows(
        db,
        '''SELECT id,kind,purity,remaining,units,created_year,expires_year,status,collector
           FROM tribulation_byproducts WHERE settlement=? ORDER BY created_year DESC,id DESC''',
        (site,),
        page,
    ):
        col = f' by #{collector}' if collector is not None else ''
        print(
            f'#{bid} {kind} [{status}{col}] | purity {purity} | {rem}/{units} units | yr {yr}-{exp}'
        )
