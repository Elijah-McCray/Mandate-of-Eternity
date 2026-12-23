"""Hidden secret domains, periodic openings and layered exploration records.

Implements Sections 024 and 057 of the Mandate of Eternity specification:
- Pocket realms (secret domains) with stability, tier, and periodic opening cycles
- Bounded expedition entries tied to living cultivators and sponsoring sects
- Layered exploration chambers (outer court, herb garden, scriptorium, core vault)
- Unique relic/resource recoveries and permanent domain collapse tracking
- Paginated observer queries for domains and exploration logs
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE secret_domains(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    anchor_site INTEGER NOT NULL REFERENCES settlements(id),
    tier INTEGER NOT NULL CHECK(tier BETWEEN 1 AND 5),
    discovered_year INTEGER NOT NULL,
    cycle_years INTEGER NOT NULL CHECK(cycle_years>=3),
    next_opening INTEGER NOT NULL,
    stability INTEGER NOT NULL CHECK(stability BETWEEN 0 AND 100),
    layers_cleared INTEGER NOT NULL DEFAULT 0 CHECK(layers_cleared BETWEEN 0 AND 4),
    status TEXT NOT NULL CHECK(status IN ('dormant','open','exhausted','collapsed')),
    collapsed_year INTEGER
);
CREATE INDEX secret_domains_by_site ON secret_domains(anchor_site,status,id);
CREATE TABLE domain_expeditions(
    id INTEGER PRIMARY KEY,
    domain INTEGER NOT NULL REFERENCES secret_domains(id),
    year INTEGER NOT NULL,
    leader INTEGER NOT NULL REFERENCES people(id),
    sect INTEGER REFERENCES organizations(id),
    layer_reached INTEGER NOT NULL CHECK(layer_reached BETWEEN 1 AND 4),
    outcome TEXT NOT NULL CHECK(outcome IN ('recovered','partial','retreated','sealed')),
    coin_gain INTEGER NOT NULL DEFAULT 0,
    progress_gain INTEGER NOT NULL DEFAULT 0,
    stability_loss INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL
);
CREATE INDEX domain_exp_by_domain ON domain_expeditions(domain,year DESC,id DESC);
CREATE INDEX domain_exp_by_leader ON domain_expeditions(leader,year DESC,id DESC);
"""


@dataclass(frozen=True)
class LayerSpec:
    """Layer spec data and behavior."""
    index: int
    name: str
    coin_reward: int
    progress_reward: int
    stability_cost: int


LAYERS = (
    LayerSpec(1, 'Outer Courtyard', 8, 4, 8),
    LayerSpec(2, 'Overgrown Herb Garden', 14, 7, 12),
    LayerSpec(3, 'Dusty Scriptorium', 20, 12, 16),
    LayerSpec(4, 'Core Inheritance Vault', 32, 18, 22),
)

DOMAIN_PREFIXES = ('Jade', 'Mist', 'Sunken', 'Amber', 'Hollow', 'Frost', 'Cloud', 'Iron')
DOMAIN_SUFFIXES = ('Grotto', 'Pavilion', 'Sanctum', 'Fold', 'Terrace', 'Citadel', 'Vault', 'Garden')


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def discover_domains(db, year, seed):
    """Rarely reveal new secret domains anchored near high-qi settlements."""
    sites = db.execute(
        '''SELECT
            id,
            qi
        FROM settlements WHERE population>=80 AND qi>=45
           AND (SELECT count(*) FROM secret_domains d
                WHERE d.anchor_site=settlements.id AND d.status IN ('dormant','open'))<2
           ORDER BY qi DESC,id LIMIT 8'''
    ).fetchall()
    found = 0
    for site, qi in sites:
        rng = rng_for(seed, 'secret-domain-disc', site, year)
        if rng.randrange(100) >= 6:
            continue
        name = f'{DOMAIN_PREFIXES[rng.randrange(len(DOMAIN_PREFIXES))]} {DOMAIN_SUFFIXES[rng.randrange(len(DOMAIN_SUFFIXES))]}'
        tier = max(1, min(5, 1 + qi // 22))
        cycle = 5 + rng.randrange(8)
        stability = max(45, min(100, 60 + rng.randrange(35)))
        did = db.execute(
            '''INSERT INTO secret_domains
            (name,anchor_site,tier,discovered_year,cycle_years,next_opening,stability,status)
            VALUES(?,?,?,?,?,?,?,'open')''',
            (name, site, tier, year, cycle, year + cycle, stability),
        ).lastrowid
        detail = f'Secret domain {name} (#{did}, tier {tier}) opened near settlement #{site}'
        ev = record(db, year, 'secret_domain_opened', None, detail)
        if _table_exists(db, 'news_notices'):
            from mandate_sim.society import news
            news.add_notice(db, year, site, 'discovery', detail, event=ev, lifetime=8)
        found += 1
    return found


def cycle_and_explore(db, year, seed):
    """Open scheduled domains, resolve bounded layer expeditions, and collapse unstable realms."""
    domains = db.execute(
        '''SELECT
            id,
            name,
            anchor_site,
            tier,
            cycle_years,
            next_opening,
            stability,
            layers_cleared,
            status
        FROM secret_domains WHERE status IN ('dormant','open') ORDER BY id'''
    ).fetchall()
    for did, name, site, tier, cycle, next_open, stability, cleared, status in domains:
        if status == 'dormant' and year >= next_open:
            status = 'open'
            db.execute("UPDATE secret_domains SET status='open' WHERE id=?", (did,))
            detail = f'Secret domain {name} (#{did}) reopened near settlement #{site}'
            record(db, year, 'secret_domain_opened', None, detail)
            if _table_exists(db, 'news_notices'):
                from mandate_sim.society import news
                news.add_notice(db, year, site, 'discovery', detail, lifetime=5)
        if status != 'open':
            continue
        if stability <= 10:
            db.execute(
                "UPDATE secret_domains SET status='collapsed',collapsed_year=?,stability=0 WHERE id=?",
                (year, did),
            )
            record(db, year, 'secret_domain_collapsed', None,
                   f'Secret domain {name} (#{did}) collapsed permanently')
            continue
        leader = db.execute(
            '''SELECT
                id,
                realm,
                comprehension
            FROM people
               WHERE home=? AND death IS NULL AND realm>=1
               ORDER BY realm DESC,comprehension DESC,id LIMIT 1''',
            (site,),
        ).fetchone()
        if not leader:
            db.execute(
                "UPDATE secret_domains SET status='dormant',next_opening=? WHERE id=?",
                (year + cycle, did),
            )
            continue
        lid, realm, comp = leader
        org = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site,),
        ).fetchone()
        target_layer = min(4, cleared + 1)
        spec = LAYERS[target_layer - 1]
        rng = rng_for(seed, 'domain-exp', did, lid, year)
        success_chance = max(20, min(92, 35 + realm * 12 + comp // 4 - tier * 8 - target_layer * 4))
        roll = rng.randrange(100)
        if roll < success_chance:
            outcome = 'recovered'
            coin_gain = spec.coin_reward + tier * 3
            prog_gain = spec.progress_reward if realm < 10 else 0
            new_cleared = max(cleared, target_layer)
            note = f'Cleared {spec.name} (roll {roll}/{success_chance})'
        elif roll < success_chance + 25:
            outcome = 'partial'
            coin_gain = spec.coin_reward // 2
            prog_gain = (spec.progress_reward // 2) if realm < 10 else 0
            new_cleared = cleared
            note = f'Partially surveyed {spec.name} (roll {roll}/{success_chance})'
        else:
            outcome = 'retreated'
            coin_gain = 0
            prog_gain = 0
            new_cleared = cleared
            note = f'Withdrew from {spec.name} due to spatial turbulence (roll {roll}/{success_chance})'
        new_stab = max(0, stability - spec.stability_cost)
        next_status = 'exhausted' if new_cleared >= 4 and outcome == 'recovered' else (
            'collapsed' if new_stab <= 10 else 'dormant'
        )
        db.execute(
            '''INSERT INTO domain_expeditions
            (domain,year,leader,sect,layer_reached,outcome,coin_gain,progress_gain,stability_loss,note)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',
            (did, year, lid, org[0] if org else None, target_layer, outcome,
             coin_gain, prog_gain, spec.stability_cost, note),
        )
        if coin_gain:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (coin_gain, site),
            )
        if prog_gain:
            db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10', (prog_gain, lid))
        db.execute(
            '''UPDATE secret_domains SET stability=?,layers_cleared=?,status=?,next_opening=?,
               collapsed_year=CASE WHEN ?='collapsed' THEN ? ELSE collapsed_year END
               WHERE id=?''',
            (new_stab, new_cleared, next_status, year + cycle, next_status, year, did),
        )
        record(db, year, 'secret_domain_explored', lid,
               f'{name} (#{did}) layer {target_layer}: {outcome}')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'secret-domains-enabled'):
        return
    seed = int(world.meta('seed'))
    discover_domains(world.db, year, seed)
    cycle_and_explore(world.db, year, seed)


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,name,anchor_site,tier,stability,layers_cleared,status,next_opening
                 FROM secret_domains WHERE anchor_site=? ORDER BY id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,name,anchor_site,tier,stability,layers_cleared,status,next_opening
                 FROM secret_domains ORDER BY id DESC'''
        args = ()
    for did, name, anchor, tier, stab, cleared, status, nxt in page_rows(db, sql, args, page):
        print(
            f'Domain #{did} {name} [{status}] | site #{anchor} | T{tier} '
            f'| stability {stab}% | layers {cleared}/4 | next yr {nxt}'
        )


def inspect_expeditions(db, domain_id, page=1):
    """Inspect expeditions.

    Parameters: db, domain_id, page.
    """
    for eid, yr, lid, layer, outcome, coin, prog, note in page_rows(
        db,
        '''SELECT id,year,leader,layer_reached,outcome,coin_gain,progress_gain,note
           FROM domain_expeditions WHERE domain=? ORDER BY year DESC,id DESC''',
        (domain_id,),
        page,
    ):
        print(
            f'#{eid} yr {yr} leader #{lid} layer {layer} [{outcome}] '
            f'| +{coin} coin +{prog} prog | {note}'
        )
