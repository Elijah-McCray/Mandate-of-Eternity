"""Separate site discovery events, scoped access policies, and visitor logs.

Implements Sections 079, 081, and 089 of the Mandate of Eternity specification:
- Separates objective site existence (`excavation_sites`) from personal
  knowledge events (`site_discoveries`) so individuals only know about sites
  they actually discover or are informed about.
- Tracks explicit site access policies (`open`, `sponsored`, `restricted`,
  `sealed`) and records actual permitted visitor entries (`site_visit_logs`).
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE site_access_policies(
    site INTEGER PRIMARY KEY REFERENCES excavation_sites(id),
    access_mode TEXT NOT NULL CHECK(access_mode IN ('open','sponsored','restricted','sealed')),
    keeper_org INTEGER REFERENCES organizations(id),
    updated_year INTEGER NOT NULL
);
CREATE TABLE site_discoveries(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES excavation_sites(id),
    discoverer INTEGER NOT NULL REFERENCES people(id),
    discovered_year INTEGER NOT NULL,
    source_kind TEXT NOT NULL CHECK(source_kind IN ('survey','rumor','archive_map','accident')),
    confidence_pct INTEGER NOT NULL CHECK(confidence_pct BETWEEN 10 AND 100),
    UNIQUE(site,discoverer)
);
CREATE TABLE site_visit_logs(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES excavation_sites(id),
    visitor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('admitted','denied_policy','observed'))
);
CREATE INDEX sd_by_site ON site_discoveries(site,discovered_year DESC);
CREATE INDEX svl_by_site_yr ON site_visit_logs(site,year DESC,id DESC);
"""

ACCESS_MODES = ('open', 'sponsored', 'restricted', 'sealed')
SOURCES = ('survey', 'rumor', 'archive_map', 'accident')


@dataclass(frozen=True)
class AccessOutcome:
    """Compact result of checking a visitor against a site's access policy."""
    admitted: bool
    mode: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_site_knowledge(db, year, seed):
    if not _has_table(db, 'excavation_sites'):
        return
    sites = db.execute(
        'SELECT id,settlement FROM excavation_sites ORDER BY id LIMIT 16'
    ).fetchall()
    for site_id, sett_id in sites:
        pol = db.execute(
            'SELECT access_mode FROM site_access_policies WHERE site=?', (site_id,)
        ).fetchone()
        if not pol:
            rng = rng_for(seed, 'site-policy', site_id, year)
            mode = ACCESS_MODES[rng.randrange(len(ACCESS_MODES))]
            org_row = db.execute(
                'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
                (sett_id,),
            ).fetchone()
            db.execute(
                '''INSERT OR IGNORE INTO site_access_policies(site,access_mode,keeper_org,updated_year)
                   VALUES(?,?,?,?)''',
                (site_id, mode, org_row[0] if org_row else None, year),
            )
            pol = (mode,)
        person = db.execute(
            '''SELECT id FROM people WHERE home=? AND death IS NULL
               ORDER BY id DESC LIMIT 1''',
            (sett_id,),
        ).fetchone()
        if not person:
            continue
        pid = person[0]
        rng = rng_for(seed, 'site-discover', site_id, pid, year)
        if rng.randrange(100) < 28:
            src = SOURCES[rng.randrange(len(SOURCES))]
            conf = 40 + rng.randrange(61)
            db.execute(
                '''INSERT OR IGNORE INTO site_discoveries
                   (site,discoverer,discovered_year,source_kind,confidence_pct)
                   VALUES(?,?,?,?,?)''',
                (site_id, pid, year, src, conf),
            )
        knows = db.execute(
            'SELECT 1 FROM site_discoveries WHERE site=? AND discoverer=?',
            (site_id, pid),
        ).fetchone()
        if knows and rng.randrange(100) < 22:
            mode = pol[0]
            outcome = 'admitted' if mode in ('open', 'sponsored') else 'denied_policy'
            db.execute(
                '''INSERT INTO site_visit_logs(site,visitor,year,outcome)
                   VALUES(?,?,?,?)''',
                (site_id, pid, year, outcome),
            )


def step(world, year):
    if not rules.get(world.db, 'site-knowledge-enabled'):
        return
    _step_site_knowledge(world.db, year, world.seed)


def inspect(db, page=1):
    """Display site discovery knowledge records distinct from site creation."""
    for did, site_id, pid, yr, src, conf in page_rows(
        db,
        '''SELECT id,site,discoverer,discovered_year,source_kind,confidence_pct
           FROM site_discoveries ORDER BY discovered_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Discovery #{did} | site #{site_id} known to person #{pid} | '
            f'yr {yr} via {src} ({conf}% conf)'
        )
