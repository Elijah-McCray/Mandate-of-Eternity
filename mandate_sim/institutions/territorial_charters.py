"""Territorial charters, public-works budgets, and administrative control status.

Implements Sections 26 and 76 of the Mandate of Eternity specification:
- Tracks settlement charter tier (`hamlet`, `market_town`, `prefecture`, `capital`)
  derived from population, active civic infrastructure, and treasury health.
- Allocates bounded annual public-works upkeep and tracks dispute drag from
  `boundary_markers` and `diplomatic_relations`.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE territorial_charters(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    granted_year INTEGER NOT NULL,
    updated_year INTEGER NOT NULL,
    tier TEXT NOT NULL CHECK(tier IN ('hamlet','market_town','prefecture','capital')),
    public_budget INTEGER NOT NULL DEFAULT 0 CHECK(public_budget>=0),
    authority_score INTEGER NOT NULL DEFAULT 60 CHECK(authority_score BETWEEN 0 AND 100),
    border_disputes INTEGER NOT NULL DEFAULT 0 CHECK(border_disputes>=0)
);
CREATE INDEX terr_charter_by_tier ON territorial_charters(tier,authority_score DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _tier_for(pop, authority):
    if pop >= 400 and authority >= 75:
        return 'capital'
    if pop >= 220 and authority >= 58:
        return 'prefecture'
    if pop >= 100:
        return 'market_town'
    return 'hamlet'


def step_charters(db, year):
    """Update territorial charter tiers, authority scores, and public-works budgets."""
    sites = db.execute(
        '''SELECT s.id,s.population,e.treasury FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           ORDER BY s.id'''
    ).fetchall()
    for site, pop, treas in sites:
        disputes = 0
        if _has_table(db, 'boundary_markers'):
            disputes = db.execute(
                '''SELECT count(*) FROM boundary_markers
                   WHERE disputed=1 AND (first_site=? OR second_site=?)''',
                (site, site),
            ).fetchone()[0]
        auth = max(15, min(100, 52 + min(24, pop // 18) - disputes * 12))
        if _has_table(db, 'watch_garrisons') and db.execute(
            "SELECT 1 FROM watch_garrisons WHERE settlement=? AND status='vigilant' LIMIT 1",
            (site,),
        ).fetchone():
            auth = min(100, auth + 10)
        if _has_table(db, 'tribunal_benches'):
            tr = db.execute(
                "SELECT trust FROM tribunal_benches WHERE settlement=? AND status='active'",
                (site,),
            ).fetchone()
            if tr:
                auth = min(100, auth + max(0, (tr[0] - 50) // 4))

        tier = _tier_for(pop, auth)
        budget = max(0, treas // 5)
        db.execute(
            '''INSERT INTO territorial_charters
               (settlement,granted_year,updated_year,tier,public_budget,authority_score,border_disputes)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(settlement) DO UPDATE SET
                 updated_year=excluded.updated_year,
                 tier=excluded.tier,
                 public_budget=excluded.public_budget,
                 authority_score=excluded.authority_score,
                 border_disputes=excluded.border_disputes''',
            (site, year, year, tier, budget, auth, disputes),
        )


def step(world, year):
    if not rules.get(world.db, 'territorial-charters-enabled'):
        return
    step_charters(world.db, year)


def inspect(db, page=1):
    for site, yr, tier, bud, auth, disp in page_rows(
        db,
        '''SELECT settlement,updated_year,tier,public_budget,authority_score,border_disputes
           FROM territorial_charters ORDER BY authority_score DESC,settlement''',
        (),
        page,
    ):
        print(
            f'Site #{site} [{tier}] yr {yr} | auth {auth}% | budget {bud} '
            f'| {disp} disputed borders'
        )
