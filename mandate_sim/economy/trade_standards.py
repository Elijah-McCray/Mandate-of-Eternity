"""Cross-profession measurement standards, adoption and production interoperability.

Implements Section 107 of the Mandate of Eternity specification:
- Guild/sect-authored technical standards (dosage units, purity scales,
  rune-grid tolerances, alloy grades, standardized weights)
- Settlement adoption tracking and cross-town diffusion over trade routes
- Revision history and measurable quality/efficiency bonuses for adopters
- Paginated observer queries for standards and adoption footprints
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE technical_standards(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    domain TEXT NOT NULL CHECK(domain IN (
        'weights','dosage','purity','rune_grid','alloy_grade','archival_format'
    )),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>=1),
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    author INTEGER NOT NULL REFERENCES people(id),
    published_year INTEGER NOT NULL,
    quality_bonus INTEGER NOT NULL CHECK(quality_bonus BETWEEN 1 AND 8),
    UNIQUE(name,revision)
);
CREATE INDEX standards_by_domain ON technical_standards(domain,revision DESC,id DESC);
CREATE TABLE standard_adoptions(
    standard INTEGER NOT NULL REFERENCES technical_standards(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    adopted_year INTEGER NOT NULL,
    via_site INTEGER REFERENCES settlements(id),
    PRIMARY KEY(standard,settlement)
);
CREATE INDEX adoptions_by_site ON standard_adoptions(settlement,adopted_year DESC);
"""

STANDARD_TEMPLATES = (
    ('Standard Grain & Herb Weight', 'weights', 2),
    ('Measured Apothecary Dosage Scale', 'dosage', 3),
    ('Three-Test Ore Purity Assay', 'purity', 3),
    ('Square-Grid Talisman Tolerance', 'rune_grid', 4),
    ('Four-Mark Bronze Alloy Grade', 'alloy_grade', 3),
    ('Folio Index & Margin Convention', 'archival_format', 2),
)


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def publish_standards(db, year, seed):
    """Allow thriving guilds/settlements with skilled scholars to publish new technical standards."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=140 AND s.shortage=0 AND e.treasury>=35
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    published = 0
    for site, treasury in sites:
        rng = rng_for(seed, 'std-pub', site, year)
        if rng.randrange(100) >= 22:
            continue
        author = db.execute(
            '''SELECT
                p.id,
                p.comprehension
            FROM people p JOIN professions f ON f.person=p.id
               WHERE p.home=? AND p.death IS NULL AND f.profession IN ('scribe','artisan','healer')
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (site,),
        ).fetchone()
        if not author:
            continue
        aid, comp = author
        name, domain, base_bonus = STANDARD_TEMPLATES[rng.randrange(len(STANDARD_TEMPLATES))]
        latest = db.execute(
            'SELECT max(revision) FROM technical_standards WHERE name=?', (name,)
        ).fetchone()[0]
        if latest is not None and latest >= 4:
            continue
        next_rev = (latest or 0) + 1
        bonus = min(8, base_bonus + (next_rev - 1) + int(comp >= 70))
        if not db.execute(
            'UPDATE settlement_economy SET treasury=treasury-8 WHERE settlement=? AND treasury>=35',
            (site,),
        ).rowcount:
            continue
        sid = db.execute(
            '''INSERT INTO technical_standards
            (name,domain,revision,origin_site,author,published_year,quality_bonus)
            VALUES(?,?,?,?,?,?,?)''',
            (name, domain, next_rev, site, aid, year, bonus),
        ).lastrowid
        db.execute(
            'INSERT OR IGNORE INTO standard_adoptions VALUES(?,?,?,NULL)',
            (sid, site, year),
        )
        detail = f'Published {name} rev {next_rev} ({domain}, +{bonus} quality) at settlement #{site}'
        ev = record(db, year, 'standard_published', aid, detail)
        if _table_exists(db, 'news_notices'):
            from mandate_sim.society import news
            news.add_notice(db, year, site, 'economy', detail, event=ev, witness=aid, lifetime=8)
        published += 1
    return published


def diffuse_standards(db, year, seed):
    """Spread adopted standards along active regional trade corridors."""
    if not _table_exists(db, 'regional_relations'):
        return 0
    rows = db.execute(
        '''SELECT
            a.standard,
            a.settlement,
            r.first,
            r.second,
            t.name
        FROM standard_adoptions a
           JOIN technical_standards t ON t.id=a.standard
           JOIN regional_relations r ON r.first=a.settlement OR r.second=a.settlement
           WHERE r.trust>=55
           ORDER BY a.standard,a.settlement LIMIT 40'''
    ).fetchall()
    adopted = 0
    for std_id, via_site, first_s, second_s, std_name in rows:
        target = second_s if first_s == via_site else first_s
        if db.execute(
            'SELECT 1 FROM standard_adoptions WHERE standard=? AND settlement=?',
            (std_id, target),
        ).fetchone():
            continue
        rng = rng_for(seed, 'std-adopt', std_id, target, year)
        if rng.randrange(100) >= 30:
            continue
        db.execute(
            'INSERT OR IGNORE INTO standard_adoptions VALUES(?,?,?,?)',
            (std_id, target, year, via_site),
        )
        record(
            db, year, 'standard_adopted', None,
            f'Settlement #{target} adopted {std_name} (#{std_id}) from #{via_site}',
        )
        adopted += 1
    return adopted


def domain_bonus(db, site, domain):
    """Return the highest quality bonus adopted by `site` for `domain`."""
    if not _table_exists(db, 'standard_adoptions'):
        return 0
    row = db.execute(
        '''SELECT coalesce(max(t.quality_bonus),0) FROM standard_adoptions a
           JOIN technical_standards t ON t.id=a.standard
           WHERE a.settlement=? AND t.domain=?''',
        (site, domain),
    ).fetchone()
    return row[0] if row else 0


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'standards-enabled'):
        return
    seed = int(world.meta('seed'))
    publish_standards(world.db, year, seed)
    diffuse_standards(world.db, year, seed)


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for sid, name, dom, rev, origin, yr, bonus, adopters in page_rows(
        db,
        '''SELECT t.id,t.name,t.domain,t.revision,t.origin_site,t.published_year,t.quality_bonus,
                  (SELECT count(*) FROM standard_adoptions a WHERE a.standard=t.id)
           FROM technical_standards t ORDER BY t.published_year DESC,t.id DESC''',
        (),
        page,
    ):
        print(
            f'#{sid} {name} v{rev} [{dom}] | origin #{origin} yr {yr} '
            f'| +{bonus} quality | {adopters} towns adopted'
        )


def inspect_site(db, site, page=1):
    """Inspect site.

    Parameters: db, site, page.
    """
    for sid, name, dom, rev, adopted_yr, via, bonus in page_rows(
        db,
        '''SELECT t.id,t.name,t.domain,t.revision,a.adopted_year,a.via_site,t.quality_bonus
           FROM standard_adoptions a JOIN technical_standards t ON t.id=a.standard
           WHERE a.settlement=? ORDER BY a.adopted_year DESC,t.id DESC''',
        (site,),
        page,
    ):
        src = f'from #{via}' if via is not None else 'originator'
        print(f'#{sid} {name} v{rev} [{dom}] | +{bonus} quality | adopted yr {adopted_yr} ({src})')
